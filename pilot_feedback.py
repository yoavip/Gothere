"""Pilot feedback storage. No chat or location collection."""
import os
import hashlib
import secrets
import uuid
import re
import json
from contextlib import contextmanager

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def authorize(token, variable):
    expected = os.getenv(variable, "")
    other = os.getenv("PILOT_ADMIN_TOKEN" if variable == "PILOT_INVITE_TOKEN" else "PILOT_INVITE_TOKEN", "")
    if expected and other and secrets.compare_digest(digest(expected), digest(other)):
        raise PermissionError("Pilot credentials must be distinct")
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
            cur.execute("SELECT pg_advisory_xact_lock(718182)")
            cur.execute("CREATE SCHEMA IF NOT EXISTS gothere_private")
            cur.execute("REVOKE ALL ON SCHEMA gothere_private FROM PUBLIC")
            cur.execute("""CREATE TABLE IF NOT EXISTS gothere_private.pilot_session (
                id UUID PRIMARY KEY, token_hash TEXT NOT NULL, created_at TIMESTAMPTZ DEFAULT now())""")
            cur.execute("""CREATE TABLE IF NOT EXISTS gothere_private.pilot_feedback (
                id UUID PRIMARY KEY, session_id UUID NOT NULL REFERENCES gothere_private.pilot_session(id) ON DELETE CASCADE,
                created_at TIMESTAMPTZ DEFAULT now(), rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                category TEXT NOT NULL, outcome TEXT NOT NULL, comment TEXT, version TEXT)""")
            cur.execute("DELETE FROM gothere_private.pilot_session WHERE created_at < now()-interval '30 days'")
            cur.execute("ALTER TABLE gothere_private.pilot_feedback ADD COLUMN IF NOT EXISTS event_id UUID")
            cur.execute("""CREATE TABLE IF NOT EXISTS gothere_private.pilot_operation (event_id UUID PRIMARY KEY, session_id UUID NOT NULL REFERENCES gothere_private.pilot_session(id) ON DELETE CASCADE, created_at TIMESTAMPTZ DEFAULT now(), operation TEXT NOT NULL, elapsed_ms INTEGER NOT NULL, success BOOLEAN NOT NULL)""")
            cur.execute("ALTER TABLE gothere_private.pilot_operation ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb")
            cur.execute("REVOKE ALL ON gothere_private.pilot_session, gothere_private.pilot_feedback, gothere_private.pilot_operation FROM PUBLIC")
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
    try:
        sid = uuid.UUID(sid)
    except (ValueError, TypeError, AttributeError):
        raise PermissionError("Unauthorized") from None
    if not isinstance(key, str) or not 32 <= len(key) <= 128:
        raise PermissionError("Unauthorized")
    cur.execute("SELECT token_hash FROM gothere_private.pilot_session WHERE id=%s", (sid,))
    row = cur.fetchone()
    if not row or not isinstance(key,str) or not secrets.compare_digest(row[0],digest(key)):
        raise PermissionError("Unauthorized")
    return sid

def submit(session_id, session_token, rating, category, outcome="unknown", comment=None, approved=False, event_id=None):
    validate(rating, category, outcome, comment, approved)
    fid = uuid.uuid4()
    with database() as cur:
        sid = verify(cur, session_id, session_token)
        if event_id is not None:
            event_id = uuid.UUID(event_id)
            cur.execute("SELECT 1 FROM gothere_private.pilot_operation WHERE session_id=%s AND event_id=%s AND metadata->>'status' <> 'pending'", (sid,event_id))
            if not cur.fetchone():
                raise ValueError("Unknown session event")
        cur.execute("SELECT count(*) FROM gothere_private.pilot_feedback WHERE session_id=%s",(sid,))
        if cur.fetchone()[0] >= 100:
            raise ValueError("Feedback quota reached")
        cur.execute("""INSERT INTO gothere_private.pilot_feedback(id,session_id,rating,category,outcome,comment,version,event_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",(fid,sid,rating,category,outcome,comment,os.getenv("RENDER_GIT_COMMIT"),event_id))
    return {"status":"stored","feedback_id":str(fid)}

def revoke(session_id, session_token):
    with database() as cur:
        sid = verify(cur,session_id,session_token)
        cur.execute("DELETE FROM gothere_private.pilot_session WHERE id=%s",(sid,))
    return {"status":"deleted"}

def export(admin_token):
    authorize(admin_token,"PILOT_ADMIN_TOKEN")
    with database() as cur:
        cur.execute("""SELECT f.id,f.session_id,f.created_at,f.rating,f.category,f.outcome,f.comment,f.version,f.event_id,
            o.operation,o.elapsed_ms,o.success,o.metadata
            FROM gothere_private.pilot_feedback f LEFT JOIN gothere_private.pilot_operation o
            ON f.session_id=o.session_id AND f.event_id=o.event_id ORDER BY f.created_at DESC LIMIT 1000""")
        keys=("id","session_id","created_at","rating","category","outcome","comment","version","event_id","operation","elapsed_ms","success","metadata")
        return [dict(zip(keys,[str(x) if isinstance(x,uuid.UUID) else x.isoformat() if hasattr(x,"isoformat") else x for x in row])) for row in cur.fetchall()]


OPERATIONS = {"plan_journey", "scheduled_arrivals", "live_arrivals"}
PROVIDERS = {"databus", "stride", "stride_lite", "openbus_raw", "busbuzz", "google_routes", "freebus"}
STATUSES = {"ok", "error", "no_routes", "no_results", "no_itineraries", "no_service", "not_configured",
            "requires_coordinates", "requires_stop", "unsupported_modes", "quota_exhausted",
            "quota_unavailable", "source_unavailable", "explicit_provider_required",
            "no_matched_observed_calls", "no_matching_departure", "timeout",
            "provider_error", "pending", "unknown", "busy", "cooldown", "fresh", "no_fresh_data",
            "provider_quota_limited", "provider_rejected", "unavailable", "invalid_configuration", "no_matching_itinerary"}

def safe_status(value):
    return value if isinstance(value, str) and value in STATUSES else "unknown"

def metadata(operation, result, failed=False):
    """Allowlist only evidence type/count, provider/status and release identity.
    Never store arguments, coordinates, stop IDs, line IDs, raw responses or exception text.
    """
    data = result if isinstance(result, dict) else {}
    # Missing or malformed evidence is unknown, not a successful journey.
    # Preserve explicit provider failures even if an inner payload is present.
    status = "error" if failed else safe_status(data.get("status"))
    if not failed and ("status" not in data or status == "ok"):
        if operation == "scheduled_arrivals":
            nested = data.get("result")
            nested = nested.get("structuredContent") if isinstance(nested, dict) else None
            status = safe_status(nested.get("status")) if isinstance(nested, dict) else "unknown"
            if status == "ok" and not isinstance(nested.get("departures"), list):
                status = "unknown"
        elif operation == "live_arrivals":
            scheduled = data.get("scheduled")
            status = ("ok" if scheduled else "no_service") if isinstance(scheduled, list) else "unknown"
    item = {"status": status}
    version = os.getenv("RENDER_GIT_COMMIT") or os.getenv("GIT_COMMIT") or ""
    item["version"] = version if re.fullmatch(r"[0-9a-fA-F]{40}", version) else None
    provider = data.get("provider")
    if isinstance(provider, str) and provider.lower() in PROVIDERS:
        item["provider"] = provider.lower()
    for key in ("itineraries", "routes", "scheduled", "gps", "observed_arrivals"):
        if isinstance(data.get(key), list):
            item[key + "_count"] = min(len(data[key]), 10000)
    if operation == "scheduled_arrivals":
        structured = data.get("result")
        structured = structured.get("structuredContent") if isinstance(structured, dict) else None
        if isinstance(structured, dict) and isinstance(structured.get("departures"), list):
            item["scheduled_count"] = min(len(structured["departures"]), 10000)
    for key in ("google", "independent_eta", "fallback_from"):
        part = data.get(key)
        if isinstance(part, dict):
            item[key + "_status"] = safe_status(part.get("status"))
    if operation == "live_arrivals" and isinstance(data.get("gps"), list):
        reports = []
        for group in data["gps"][:8]:
            if not isinstance(group, dict):
                continue
            peers = group.get("result")
            peers = peers.get("providers") if isinstance(peers, dict) else None
            if not isinstance(peers, list):
                continue
            for peer in peers[:8]:
                if not isinstance(peer, dict):
                    continue
                source = peer.get("source")
                if not isinstance(source, str) or source.lower() not in PROVIDERS:
                    continue
                report = {"provider": source.lower(), "status": safe_status(peer.get("status"))}
                ms = peer.get("response_ms")
                if type(ms) is int:
                    report["elapsed_ms"] = max(0,min(ms,2147483647))
                reports.append(report)
        item["provider_reports"] = reports
    evidence = data.get("evidence_kind")
    if isinstance(evidence, str) and evidence in ("scheduled", "provider_estimate", "provider_reported", "inferred", "observed"):
        item["evidence_kind"] = evidence
    return item

def reserve_operation(session_id, session_token, operation):
    if operation not in OPERATIONS:
        raise ValueError("Unsupported pilot operation")
    event = uuid.uuid4()
    with database() as cur:
        sid = verify(cur, session_id, session_token)
        cur.execute("SELECT count(*) FROM gothere_private.pilot_operation WHERE session_id=%s", (sid,))
        if cur.fetchone()[0] >= 100:
            raise ValueError("Operation quota reached")
        cur.execute("""INSERT INTO gothere_private.pilot_operation(event_id,session_id,operation,elapsed_ms,success,metadata)
            VALUES (%s,%s,%s,0,false,%s::jsonb)""",
            (event,sid,operation,json.dumps({"status":"pending"})))
    return str(event)

def finish_operation(session_id, session_token, event_id, operation, elapsed_ms, result, failed=False):
    info = metadata(operation, result, failed)
    with database() as cur:
        sid = verify(cur, session_id, session_token)
        cur.execute("""UPDATE gothere_private.pilot_operation SET elapsed_ms=%s,success=%s,metadata=%s::jsonb
            WHERE event_id=%s AND session_id=%s AND operation=%s AND metadata->>'status'='pending'""",
            (max(0,min(int(elapsed_ms),2147483647)), info["status"]=="ok",json.dumps(info),uuid.UUID(event_id),sid,operation))
        if cur.rowcount != 1:
            raise ValueError("Unknown or already completed event")

def cleanup():
    # database() purges expired sessions and cascades feedback/operation deletion.
    with database():
        pass
