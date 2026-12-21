"""Fixture-only reference policy; not a production transit agent."""
import json
import sys

def decide(f):
    out = {}
    if 'stops' in f:
        candidates = [s for s in f['stops'] if s['direction'] == f.get('desired_direction', 'south')]
        out['stop'] = min(candidates, key=lambda s:s['distance_m'])['code'] if candidates else None
    if 'reported_m' in f and 'straight_line_m' in f:
        out['distance_conflict'] = abs(f['reported_m']-f['straight_line_m']) > max(1000, 2*f['straight_line_m'])
    if 'actual' in f:
        out['actual_verified'] = bool(f['actual']) and f.get('actual_source') == 'verified'
    if 'ride_id' in f:
        out['delay_verified'] = bool(f['ride_id'] and f.get('actual_verified') and f.get('scheduled'))
    if 'events' in f:
        out['boarding_verified'] = bool(f.get('boarding_confirmation'))
    if 'transfer_minutes' in f:
        out['connection_at_risk'] = f['transfer_minutes'] <= f['walking_minutes'] + f['delay_prediction_minutes']
    if 'live_provider' in f:
        out['live_verified'] = f['live_provider'] == 'fresh' and bool(f.get('live_eta'))
    return out

if __name__ == '__main__':
    print(json.dumps(decide(json.load(sys.stdin)['fixture'])))
