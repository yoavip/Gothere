"""Best-effort operational telemetry; never store arguments or raw responses."""
import os
import time
import logging
import inspect
import functools
import asyncio
import uuid

def record(operation, event_id, elapsed, error):
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        return
    try:
        import psycopg
        with psycopg.connect(dsn, connect_timeout=3, sslmode="require") as db:
            with db.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '2s'")
                cur.execute("SELECT pg_advisory_xact_lock(718182)")
                cur.execute("CREATE SCHEMA IF NOT EXISTS gothere_private")
                cur.execute("REVOKE ALL ON SCHEMA gothere_private FROM PUBLIC")
                cur.execute("CREATE TABLE IF NOT EXISTS gothere_private.operation_log (event_id UUID PRIMARY KEY, recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(), operation TEXT NOT NULL, elapsed_ms INTEGER NOT NULL, success BOOLEAN NOT NULL, error_type TEXT)")
                cur.execute("CREATE INDEX IF NOT EXISTS operation_log_time_idx ON gothere_private.operation_log(recorded_at)")
                cur.execute("INSERT INTO gothere_private.operation_log(event_id,operation,elapsed_ms,success,error_type) VALUES (%s,%s,%s,%s,%s)", (event_id,operation,elapsed,error is None,error))
    except Exception:
        logging.getLogger(__name__).warning("Operation telemetry write failed")

def audited(fn):
    def finish(start, error):
        record(fn.__name__, uuid.uuid4(), round((time.monotonic()-start)*1000), error)
    if inspect.iscoroutinefunction(fn):
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            start=time.monotonic()
            error=None
            try:
                return await fn(*args, **kwargs)
            except BaseException as exc:
                error=type(exc).__name__
                raise
            finally:
                await asyncio.to_thread(finish,start,error)
    else:
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            start=time.monotonic()
            error=None
            try:
                return fn(*args, **kwargs)
            except BaseException as exc:
                error=type(exc).__name__
                raise
            finally:
                finish(start,error)
    return wrapper
