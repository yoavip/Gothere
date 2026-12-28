"""Controlled synthetic production smoke for #62; no real passenger or chat data.
Run only under the verified release lock, with operator-approved secrets.
"""
import getpass
import json
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = 'https://databus-mcp.onrender.com/api/v1/pilot/'
# Fixed public transit test fixture, not an actual passenger's location.
ARGS = {'stopCode': '52394', 'line': '991'}


class RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post(action, credential, data, expected=200):
    request = urllib.request.Request(BASE + action, data=json.dumps(data).encode(),
        headers={'Authorization': 'Bearer ' + credential, 'Content-Type': 'application/json'}, method='POST')
    started = time.monotonic()
    try:
        with urllib.request.build_opener(RejectRedirect).open(request, timeout=120) as r:
            status = r.status
            raw = r.read(2_000_001)
    except urllib.error.HTTPError as err:
        status, raw = err.code, err.read(8192)
    elapsed = round(time.monotonic() - started)
    print(f'{action}: HTTP {status}, {elapsed//60}:{elapsed%60:02d}', flush=True)
    if status != expected or len(raw) > 2_000_000:
        raise RuntimeError(f'{action}: unexpected status or response size')
    return json.loads(raw)


def verify_export(admin, sid, expected_ids, expected_sha):
    rows = post('export', admin, {})
    # Do not print or save the rest of the private administrator export.
    owned = [row for row in rows if row['session_id'] == sid]
    if {row['event_id'] for row in owned} != set(expected_ids) or len(owned) != len(expected_ids):
        raise RuntimeError('Synthetic export does not match the submitted feedback')
    for row in owned:
        if row['metadata'].get('version') != expected_sha or row.get('version') != expected_sha:
            raise RuntimeError('Production version does not match expected SHA')
        if row['metadata'].get('status') != 'ok' or not row['success']:
            raise RuntimeError('Synthetic operation did not succeed')
        if set(row['metadata']) - {'status','version','provider','itineraries_count','routes_count',
                'scheduled_count','gps_count','observed_arrivals_count','google_status',
                'independent_eta_status','fallback_from_status','provider_reports','evidence_kind'}:
            raise RuntimeError('Unexpected telemetry fields')
        print(f"Verified {row['operation']} correlated feedback; {row['elapsed_ms']} ms")


def smoke(invite, admin, sha):
    sid = token = None
    try:
        post('start', invite, {'consent': False}, 400)
        session = post('start', invite, {'consent': True})
        sid, token = str(uuid.UUID(session['session_id'])), session['session_token']
        post('export', token, {}, 401)
        events = []
        for operation in ('scheduled_arrivals', 'live_arrivals'):
            run = post('operation', token, {'session_id': sid, 'operation': operation, 'arguments': ARGS})
            if run.get('status') != 'completed':
                raise RuntimeError('Provider error; do not report successful journey smoke')
            event = str(uuid.UUID(run['event_id']))
            result = run.get('result', {})
            departures = (result.get('result', {}).get('structuredContent', {}).get('departures', [])
                          if operation == 'scheduled_arrivals' else result.get('scheduled', []))
            if not departures:
                raise RuntimeError('No scheduled evidence; retry in an appropriate service window')
            if operation == 'live_arrivals' and not any(
                    peer.get('status') == 'fresh' and peer.get('positions')
                    for group in result.get('gps', [])
                    for peer in group.get('result', {}).get('providers', [])):
                raise RuntimeError('No fresh GPS evidence; live acceptance not verified')
            feedback = post('feedback', token, {'session_id':sid,'event_id':event,'rating':4,
                                                 'category':'other','outcome':'unknown'})
            if feedback.get('status') != 'stored':
                raise RuntimeError('Feedback was not confirmed stored')
            events.append(event)
        verify_export(admin, sid, events, sha)
        input('Restart the SAME verified production release under the held deployment lock, then press Enter: ')
        verify_export(admin, sid, events, sha)
    finally:
        if sid and token:
            deleted = post('revoke', token, {'session_id':sid})
            if deleted.get('status') != 'deleted':
                raise RuntimeError('Synthetic session deletion not verified')
            post('feedback', token, {'session_id':sid,'rating':4,'category':'other'}, 401)
            if any(row['session_id'] == sid for row in post('export', admin, {})):
                raise RuntimeError('Synthetic feedback still visible after deletion')
            print('Verified synthetic revocation and deletion')


if __name__ == '__main__':
    if not sys.stdin.isatty():
        sys.exit('Interactive terminal required; never paste credentials into command arguments or chat.')
    sha = input('Expected production 40-character SHA (from lock and Render): ').strip()
    if not re.fullmatch('[a-f0-9]{40}', sha):
        sys.exit('Invalid SHA')
    invite = getpass.getpass('Pilot invite credential: ')
    admin = getpass.getpass('Pilot admin credential: ')
    if len(invite) < 32 or len(admin) < 32 or invite == admin:
        sys.exit('Separate valid credentials required')
    try:
        smoke(invite, admin, sha)
        print('Synthetic feedback cycle passed. Independently verify Render restart, real live evidence, MCP smoke, and mobile/free account onboarding before enrolling anyone.')
    except Exception as err:
        # Unexpected exceptions may contain data. Do not expose server response bodies.
        print(f'INCOMPLETE: {type(err).__name__}', file=sys.stderr)
        sys.exit(1)
