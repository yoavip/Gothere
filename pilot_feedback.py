"""Pilot feedback storage. No chat or location collection."""
import os
import hashlib
import secrets
import uuid
from contextlib import contextmanager

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def authorize(token, variable):
    expected = os.getenv(variable, "")
    if len(expected) < 32 or not isinstance(token, str) or not secrets.compare_digest(digest(token), digest(expected)):
        raise PermissionError("Unauthorized")

def validate(rating, category, outcome, comment, approved):
    if type(rating) is not int or not 1 <= rating <= 5:
        raise ValueError("Rating must be 1–5")
    if category not in ("accuracy", "routing", "usability", "other") or outcome not in ("arrived", "missed", "abandoned", "unknown"):
        raise ValueError("Invalid category or outcome")
    if comment is not None and (not isinstance(comment, str) or len(comment) > 1000 or approved is not True):
        raise ValueError("Comment requires explicit approval and maximum 1000 characters")

@contextmanager
def database():
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=3, sslmode="require") as db:
        with db.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout = '3s'")
            cur.execute("SELECT pg_advisory_xact_lock(718183)")
            cur.execute("CREATE SCHEMA IF NOT EXISTS gothere_private")
            cur.execute("REVOKE ALL ON SCHEMA gothere_private FROM PUBLIC")
            cur.execute("""CREATE TABLE IF NOT EXISTS gothere_private.pilot_session (
                id UUID PRIMARY KEY, token_hash TEXT NOT NULL, created_at TIMESTAMPTZ DEFAULT now())""")
            cur.execute("""CREATE TABLE IF NOT EXISTS gothere_private.pilot_feedback (
                id UUID PRIMARY KEY, session_id UUID NOT NULL REFERENCES gothere_private.pilot_session(id) ON DELETE CASCADE,
                created_at TIMESTAMPTZ DEFAULT now(), rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                category TEXT NOT NULL, outcome TEXT NOT NULL, comment TEXT, version TEXT)""")
            cur.execute("DELETE FROM gothere_private.pilot_session WHERE created_at < now()-interval '30 days'")
            yield cur

def start(token, consent):
    authorize(token, "PILOT_INVITE_TOKEN")
    if consent is not True:
        raise ValueError("Consent required")
    sid, key = uuid.uuid4(), secrets.token_urlsafe(32)
    with database() as cur:
        cur.execute("SELECT count(*) FROM gothere_private.pilot_session")
        if cur.fetchone()[0] >= 100:
            raise ValueError("Pilot capacity reached")
        cur.execute("INSERT INTO gothere_private.pilot_session(id,token_hash) VALUES (%s,%s)", (sid,digest(key)))
    return {"session_id":str(sid),"session_token":key}

def verify(cur, sid, key):
    sid = uuid.UUID(sid)
    cur.execute("SELECT token_hash FROM gothere_private.pilot_session WHERE id=%s", (sid,))
    row = cur.fetchone()
    if not row or not isinstance(key,str) or not secrets.compare_digest(row[0],digest(key)):
        raise PermissionError("Unauthorized")
    return sid

def submit(session_id, session_token, rating, category, outcome="unknown", comment=None, approved=False):
    validate(rating, category, outcome, comment, approved)
    fid = uuid.uuid4()
    with database() as cur:
        sid = verify(cur, session_id, session_token)
        cur.execute("SELECT count(*) FROM gothere_private.pilot_feedback WHERE session_id=%s",(sid,))
        if cur.fetchone()[0] >= 100:
            raise ValueError("Feedback quota reached")
        cur.execute("""INSERT INTO gothere_private.pilot_feedback(id,session_id,rating,category,outcome,comment,version)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",(fid,sid,rating,category,outcome,comment,os.getenv("RENDER_GIT_COMMIT")))
    return {"status":"stored","feedback_id":str(fid)}

def revoke(session_id, session_token):
    with database() as cur:
        sid = verify(cur,session_id,session_token)
        cur.execute("DELETE FROM gothere_private.pilot_session WHERE id=%s",(sid,))
    return {"status":"deleted"}

def export(admin_token):
    authorize(admin_token,"PILOT_ADMIN_TOKEN")
    with database() as cur:
        cur.execute("""SELECT id,session_id,created_at,rating,category,outcome,comment,version
            FROM gothere_private.pilot_feedback ORDER BY created_at DESC LIMIT 1000""")
        keys=("id","session_id","created_at","rating","category","outcome","comment","version")
        return [dict(zip(keys,[str(x) if isinstance(x,uuid.UUID) else x.isoformat() if hasattr(x,"isoformat") else x for x in row])) for row in cur.fetchall()]
