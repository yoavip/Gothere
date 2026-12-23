"""Compare multiple frozen ETA versions against one permitted reference and later arrival bounds."""
import argparse
import json
from datetime import datetime
from pathlib import Path

def instant(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.utcoffset() is None:
        raise ValueError('timezone required')
    return t.timestamp()

def error_bounds(eta, lo, hi):
    return {'min_abs_error_s':max(lo-eta,eta-hi,0),
            'max_abs_error_s':max(abs(eta-lo),abs(eta-hi))}

def verdict(a,b):
    if a['max_abs_error_s']<b['min_abs_error_s']:
        return 'internal_better_for_entire_interval'
    if b['max_abs_error_s']<a['min_abs_error_s']:
        return 'reference_better_for_entire_interval'
    return 'indeterminate'

def score(case):
    out={'case_id':case['case_id'],'capture_id':case['capture_id'],
         'synthetic':case['synthetic'],'versions':[]}
    reference=case.get('reference')
    actual=case.get('arrival')
    if not reference or not actual or case.get('match_status')!='verified':
        return {**out,'status':'unscorable_missing_or_ambiguous_evidence'}
    if reference.get('kind')!='live_prediction':
        return {**out,'status':'unscorable_nonlive_reference'}
    if not case['synthetic'] and reference.get('retention')!='authorized':
        return {**out,'status':'unscorable_reference_retention_not_authorized'}
    key=case['trip_stop_key']
    if not case.get('frozen_input_id'):
        return {**out,'status':'unscorable_missing_frozen_input'}
    if reference['trip_stop_key']!=key or actual['trip_stop_key']!=key:
        return {**out,'status':'unscorable_identity_mismatch'}
    if actual.get('kind') not in ('observed_arrival','inferred_gps_bracket'):
        return {**out,'status':'unscorable_actual_kind'}
    capture=instant(case['captured_at'])
    lo,hi=instant(actual['earliest']),instant(actual['latest'])
    if lo>hi or capture>=lo or (actual['kind']=='observed_arrival' and lo!=hi):
        return {**out,'status':'unscorable_time_bounds'}
    if case.get('capture_precision')!='exact':
        return {**out,'status':'unscorable_capture_time_uncertain'}
    r_eta=instant(reference['eta'])
    if r_eta<capture:
        return {**out,'status':'unscorable_reference_in_past'}
    rb=error_bounds(r_eta,lo,hi)
    versions=set()
    for p in case['predictions']:
        version=p['version']
        if version in versions:
            raise ValueError('duplicate version')
        versions.add(version)
        row={'version':version,'mode':p.get('mode')}
        if p['trip_stop_key']!=key:
            row['status']='identity_mismatch'
        elif p.get('frozen_input_id')!=case['frozen_input_id']:
            row['status']='different_frozen_input'
        elif p.get('mode')!='replay' or instant(p['prediction_at'])!=capture:
            row['status']='not_same_frozen_replay_time'
        elif instant(p['latest_input_received_at'])>capture:
            row['status']='future_input'
        elif instant(p['eta'])<capture:
            row['status']='expired_prediction'
        else:
            errors=error_bounds(instant(p['eta']),lo,hi)
            row.update(status='scored',**errors,verdict=verdict(errors,rb))
        out['versions'].append(row)
    return {**out,'status':'scored' if any(x['status']=='scored' for x in out['versions']) else 'no_eligible_predictions',
            'arrival_kind':actual['kind'],'arrival_span_s':hi-lo,'reference_error':rb}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('case',type=Path)
    print(json.dumps(score(json.loads(p.parse_args().case.read_text())),indent=2))
