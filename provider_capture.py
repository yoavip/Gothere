"""Public transit HTTP capture: central Postgres plus a local retry spool.

Never capture request headers, credentials, arbitrary URLs, or user text.
Only explicitly allowlisted public transport sources are admitted. Google and
other contractual sources need separate metadata-only integration.
"""
from contextvars import ContextVar
import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl
from urllib.error import HTTPError

LOG = logging.getLogger(__name__)
HOSTS = {'open-bus-stride-api.hasadna.org.il': 'stride',
         'd2uqtzxw09mygh.cloudfront.net': 'stride_lite',
         'open-bus-siri-requester.hasadna.org.il': 'openbus_raw'}
PUBLIC = {'gtfs_stops','gtfs_routes','gtfs_rides','gtfs_ride_stops',
          'siri_rides','siri_vehicle_locations','siri_stops',
          'stop_arrivals','rides_execution','route_timetable'}
SAFE_FILTER = re.compile(r'^(limit|offset|gtfs_(?:stop|ride|route)_ids|gtfs_stop__code|gtfs_route__line_refs?|gtfs_route__date_(?:from|to)|gtfs_ride__start_time_(?:from|to)|(?:arrival|recorded_at)_time_(?:from|to)|siri_routes?__line_refs?|siri_ride_ids|siri_ride__journey_ref)$')
SAFE_VALUE = re.compile(r'^[0-9TZ:+.,_-]{1,128}$')
suppress_capture = ContextVar("pilot_suppress_capture", default=False)
LOCK = threading.Lock()
LAST = {'central_writes':0,'spooled':0,'capture_errors':0}
DDL = (
    "CREATE SCHEMA IF NOT EXISTS gothere_private",
    "REVOKE ALL ON SCHEMA gothere_private FROM PUBLIC",
    "CREATE TABLE IF NOT EXISTS gothere_private.provider_payload (sha256 TEXT PRIMARY KEY, payload BYTEA NOT NULL)",
    """CREATE TABLE IF NOT EXISTS gothere_private.provider_observation (
       event_id UUID PRIMARY KEY, requested_at TIMESTAMPTZ NOT NULL,
       received_at TIMESTAMPTZ NOT NULL, provider TEXT NOT NULL, endpoint TEXT NOT NULL,
       filters JSONB NOT NULL, status TEXT NOT NULL, http_status INTEGER,
       elapsed_ms INTEGER NOT NULL, error_type TEXT, byte_count INTEGER,
       payload_sha256 TEXT REFERENCES gothere_private.provider_payload(sha256),
       retention_kind TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS provider_observation_time ON gothere_private.provider_observation(received_at)",
)
INSERT = """INSERT INTO gothere_private.provider_observation
(event_id,requested_at,received_at,provider,endpoint,filters,status,http_status,elapsed_ms,error_type,byte_count,payload_sha256,retention_kind)
VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(event_id) DO NOTHING"""

def now():
    return datetime.now(timezone.utc).isoformat()

def classify(url):
    p=urlsplit(url)
    provider=HOSTS.get(p.hostname)
    if provider is None or p.scheme!='https' or p.username or p.password:
        return None
    path=p.path
    if provider=='openbus_raw':
        if not (path=='/daemon_status.json' or re.fullmatch(r'/\d{4}/\d{2}/\d{2}/\d{2}/\d{2}\.br',path)):
            return None
        # Nationwide compressed feed: metadata first, until payload volume/privacy reviewed.
        retain=path=='/daemon_status.json'
    else:
        dataset=path.strip('/').split('/')[0]
        if path!='/openapi.json' and (dataset not in PUBLIC or path!=f'/{dataset}/list'):
            return None
        retain=path=='/openapi.json' or dataset.startswith('gtfs_') or dataset=='siri_vehicle_locations'
    filters={k:v for k,v in parse_qsl(p.query) if SAFE_FILTER.fullmatch(k) and SAFE_VALUE.fullmatch(v)}
    return provider,path,filters,retain

def spool_path():
    return Path(os.getenv('PROVIDER_CAPTURE_SPOOL','/tmp/gothere-provider-capture/events.sqlite'))

def spool(event,payload):
    path=spool_path(); path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with sqlite3.connect(path,timeout=2) as db:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('CREATE TABLE IF NOT EXISTS pending(event_id TEXT PRIMARY KEY,event TEXT NOT NULL,payload BLOB)')
        db.execute('INSERT OR IGNORE INTO pending VALUES(?,?,?)',(event['event_id'],json.dumps(event),payload))

def write_central(event,payload):
    dsn=os.getenv('DATABASE_URL')
    if not dsn:raise RuntimeError('DATABASE_URL not configured')
    import psycopg
    with psycopg.connect(dsn,connect_timeout=3,sslmode='require') as db:
        with db.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout = '3s'")
            cur.execute("SELECT pg_advisory_xact_lock(718182)")
            for statement in DDL:cur.execute(statement)
            sha=hashlib.sha256(payload).hexdigest() if payload is not None else None
            if sha is not None:
                cur.execute("INSERT INTO gothere_private.provider_payload VALUES (%s,%s) ON CONFLICT DO NOTHING",(sha,payload))
            cur.execute(INSERT,(event['event_id'],event['requested_at'],event['received_at'],event['provider'],event['endpoint'],
                        json.dumps(event['filters']),event['status'],event['http_status'],event['elapsed_ms'],
                        event['error_type'],event['byte_count'],sha,event['retention_kind']))

def flush(limit=1):
    path=spool_path()
    if not path.exists():return
    with sqlite3.connect(path,timeout=2) as db:
        for eid,raw,body in db.execute('SELECT event_id,event,payload FROM pending ORDER BY rowid LIMIT ?', (limit,)).fetchall():
            write_central(json.loads(raw),body)
            db.execute('DELETE FROM pending WHERE event_id=?',(eid,))
            db.commit()
            LAST['central_writes']+=1

def persist(event,payload):
    # Serialize retries; spool before attempting central insert. If process dies after
    # commit, retry uses the original UUID and is idempotent.
    with LOCK:
        try:
            spool(event,payload)
            LAST['spooled']+=1
        except Exception:
            LAST['capture_errors']+=1
            LOG.warning('Provider capture spool failed')
            # Still try central DB rather than silently losing the record.
            try:write_central(event,payload);LAST['central_writes']+=1
            except Exception:LOG.warning('Provider capture central write failed')
            return
        try:
            write_central(event,payload)
            with sqlite3.connect(spool_path(),timeout=2) as db:
                db.execute('DELETE FROM pending WHERE event_id=?',(event['event_id'],))
            LAST['central_writes']+=1
            flush()
        except Exception:
            LOG.warning('Provider capture pending central ingestion')

def observe(url,call):
    if suppress_capture.get():
        return call()
    info=classify(url)
    if not info:return call()
    provider,path,filters,retain=info
    event={'event_id':str(uuid.uuid4()),'requested_at':now(),'provider':provider,'endpoint':path,
           'filters':filters,'status':'error','http_status':None,'error_type':None,'byte_count':None,
           'retention_kind':'metadata_only'}
    started=time.monotonic()
    payload=None
    try:
        raw,status=call()
        event.update(status='ok',http_status=status,byte_count=len(raw))
        if retain:payload=raw;event['retention_kind']='public_payload'
        return raw,status
    except Exception as exc:
        event['error_type']=type(exc).__name__
        if isinstance(exc,HTTPError):event['http_status']=exc.code
        raise
    finally:
        event.update(received_at=now(),elapsed_ms=round((time.monotonic()-started)*1000))
        persist(event,payload)

def status():
    """Aggregate counts only, no records, query values or DB details exposed."""
    result={'configured':bool(os.getenv('DATABASE_URL')),'process':dict(LAST),'central':'unverified'}
    try:
        p=spool_path()
        if p.exists():
            with sqlite3.connect(p,timeout=2) as db:result['pending']=db.execute('SELECT count(*) FROM pending').fetchone()[0]
        else:result['pending']=0
        dsn=os.getenv('DATABASE_URL')
        if dsn:
            import psycopg
            with psycopg.connect(dsn,connect_timeout=3,sslmode='require') as db:
                with db.cursor() as cur:
                    cur.execute("SET LOCAL statement_timeout = '2s'")
                    cur.execute("""SELECT provider,status,count(*),count(payload_sha256)
                        FROM gothere_private.provider_observation
                        WHERE received_at>now()-interval '1 hour' GROUP BY provider,status""")
                    result['recent_counts']=[{'provider':p,'status':s,'events':n,'payloads':m} for p,s,n,m in cur.fetchall()]
                    result['central']='verified'
    except Exception:
        result['central']='unverified'
    return result
