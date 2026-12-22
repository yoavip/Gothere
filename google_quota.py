"""Persistent shared monthly quota; fail closed on database errors."""
import psycopg
from datetime import datetime
from zoneinfo import ZoneInfo

LIMIT = 1000

def reserve(dsn, now=None):
    month = (now or datetime.now(ZoneInfo("Asia/Jerusalem"))).astimezone(ZoneInfo("Asia/Jerusalem")).strftime("%Y-%m")
    try:
        with psycopg.connect(dsn, connect_timeout=10, sslmode="require") as db:
            with db.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '10s'")
                cur.execute("SELECT pg_advisory_xact_lock(718182)")
                cur.execute("CREATE SCHEMA IF NOT EXISTS gothere_private")
                cur.execute("REVOKE ALL ON SCHEMA gothere_private FROM PUBLIC")
                cur.execute("CREATE TABLE IF NOT EXISTS gothere_private.google_quota (month TEXT PRIMARY KEY, used INTEGER NOT NULL CHECK (used BETWEEN 0 AND 1000))")
                cur.execute("INSERT INTO gothere_private.google_quota AS q (month,used) VALUES (%s,1) ON CONFLICT (month) DO UPDATE SET used=q.used+1 WHERE q.used<%s RETURNING used", (month,LIMIT))
                row = cur.fetchone()
                if row is None:
                    raise RuntimeError("Google monthly quota exhausted")
                used = row[0]
    except psycopg.Error as exc:
        # Classify locally; never return raw connection errors or DSN.
        msg = str(exc).lower()
        category = "database_error"
        for needle, label in (
            ("password authentication failed", "authentication"),
            ("tenant or user not found", "pooler_user"),
            ("could not translate host", "dns"),
            ("timeout", "timeout"),
            ("connection refused", "connection_refused"),
            ("invalid percent", "dsn_encoding"),
            ("invalid connection option", "dsn_option"),
            ("permission denied", "permission"),
            ("network is unreachable", "network"),
        ):
            if needle in msg:
                category = label
                break
        state = exc.sqlstate or "none"
        raise RuntimeError(f"Google quota storage unavailable: {category}; {type(exc).__name__}; SQLSTATE={state}") from None
    return {"month":month,"used":used,"remaining":LIMIT-used}
