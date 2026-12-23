"""Private Postgres benchmark store; no HTTP endpoint and no secrets in Git.

Use only from an authorized process with DATABASE_URL. No image or OCR upload.
Capture metadata, a matched case and each model version are immutable records.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from .score import score, instant

DDL = (
    "CREATE SCHEMA IF NOT EXISTS gothere_private",
    "REVOKE ALL ON SCHEMA gothere_private FROM PUBLIC",
    """CREATE TABLE IF NOT EXISTS gothere_private.eta_benchmark_capture
       (capture_id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, payload JSONB NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS gothere_private.eta_benchmark_case
       (case_id TEXT PRIMARY KEY, capture_id TEXT NOT NULL REFERENCES gothere_private.eta_benchmark_capture,
        sha256 TEXT NOT NULL, payload JSONB NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS gothere_private.eta_benchmark_run
       (case_id TEXT NOT NULL REFERENCES gothere_private.eta_benchmark_case,
        version TEXT NOT NULL, sha256 TEXT NOT NULL, payload JSONB NOT NULL, PRIMARY KEY(case_id,version))""",
)

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)

def split_case(case):
    """Pure validation before persistence; synthetic test data never enters live tables."""
    if case.get('synthetic') is not False:
        raise ValueError('synthetic cases belong in offline fixtures only')
    if not case.get('source') or not case.get('retention_basis'):
        raise ValueError('explicit provenance and retention basis required')
    if case.get('reference') and case['reference'].get('retention')!='authorized':
        raise ValueError('reference retention not authorized')
    allowed={'case_id','capture_id','source','synthetic','captured_at','capture_precision','retention_basis',
             'artifact_id','trip_stop_key','match_status','reference','arrival','predictions','frozen_input_id','input_event_ids'}
    if set(case)-allowed:raise ValueError('unsupported top-level fields; no raw image/OCR payload')
    allowed_ref={'kind','retention','trip_stop_key','eta'}
    allowed_arrival={'kind','trip_stop_key','earliest','latest'}
    allowed_run={'version','mode','trip_stop_key','prediction_at','latest_input_received_at','eta','frozen_input_id'}
    if set(case.get('reference') or {})-allowed_ref or set(case.get('arrival') or {})-allowed_arrival or any(set(p)-allowed_run for p in case['predictions']):
        raise ValueError('unsupported nested fields; no raw image/OCR payload')
    capture={k:case[k] for k in ('capture_id','source','captured_at','capture_precision','retention_basis')}
    if case.get('artifact_id'):
        artifact=case['artifact_id']
        if not isinstance(artifact,str) or len(artifact)>128 or '://' in artifact or '/' in artifact:
            raise ValueError('opaque authorized private artifact ID required, not a URL or path')
        capture['artifact_id']=artifact
    instant(capture['captured_at'])
    if not case.get('frozen_input_id') or not case.get('input_event_ids'):
        raise ValueError('frozen input snapshot ID and durable provider-event IDs required')
    if not isinstance(case['input_event_ids'],list) or any(not isinstance(v,str) or len(v)>128 for v in case['input_event_ids']):
        raise ValueError('invalid provider-event IDs')
    base={k:v for k,v in case.items() if k not in capture and k!='predictions'}
    # capture_id belongs in both logical case and capture.
    base['capture_id']=capture['capture_id']
    return capture,base,case['predictions']

def connect():
    dsn=os.getenv('DATABASE_URL')
    if not dsn:raise RuntimeError('DATABASE_URL missing; private DB access required')
    import psycopg
    return psycopg.connect(dsn,connect_timeout=5,sslmode='require')

def initialize(cur):
    cur.execute("SET LOCAL statement_timeout = '5s'")
    cur.execute("SELECT pg_advisory_xact_lock(718182)")
    for sql in DDL:cur.execute(sql)

def save(case):
    capture,base,runs=split_case(case)
    entities=[('capture',(capture['capture_id'],),capture),('case',(base['case_id'],base['capture_id']),base)]
    entities += [('run',(base['case_id'],r['version']),r) for r in runs]
    sql={
      'capture':("INSERT INTO gothere_private.eta_benchmark_capture VALUES (%s,%s,%s::jsonb) ON CONFLICT DO NOTHING",
                 "SELECT sha256 FROM gothere_private.eta_benchmark_capture WHERE capture_id=%s"),
      'case':("INSERT INTO gothere_private.eta_benchmark_case VALUES (%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING",
              "SELECT sha256 FROM gothere_private.eta_benchmark_case WHERE case_id=%s"),
      'run':("INSERT INTO gothere_private.eta_benchmark_run VALUES (%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING",
             "SELECT sha256 FROM gothere_private.eta_benchmark_run WHERE case_id=%s AND version=%s")
    }
    with connect() as db:
        with db.cursor() as cur:
            initialize(cur)
            for kind,ids,value in entities:
                raw=canonical(value);digest=hashlib.sha256(raw.encode()).hexdigest()
                insert,select=sql[kind]
                cur.execute(insert,(*ids,digest,raw))
                cur.execute(select,ids[:1] if kind=='case' else ids)
                if cur.fetchone()[0]!=digest:
                    raise ValueError('immutable record conflict: '+kind)

def read(case_id):
    with connect() as db:
        with db.cursor() as cur:
            initialize(cur)
            cur.execute("""SELECT c.payload,b.payload FROM gothere_private.eta_benchmark_capture c
                        JOIN gothere_private.eta_benchmark_case b USING(capture_id) WHERE b.case_id=%s""",(case_id,))
            row=cur.fetchone()
            if not row:raise KeyError('unknown case')
            cur.execute("SELECT payload FROM gothere_private.eta_benchmark_run WHERE case_id=%s ORDER BY version",(case_id,))
            return {**row[0],**row[1],'predictions':[r[0] for r in cur.fetchall()]}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    put=sub.add_parser('put');put.add_argument('file',type=Path)
    get=sub.add_parser('score');get.add_argument('case_id')
    sub.add_parser('init')
    a=p.parse_args()
    if a.command=='put':
        save(json.loads(a.file.read_text()))
        print('private case persisted')
    elif a.command=='score':
        print(json.dumps(score(read(a.case_id)),indent=2))
    else:
        with connect() as db:
            with db.cursor() as cur:initialize(cur)
        print('private schema initialized')
