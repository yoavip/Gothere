#!/usr/bin/env python3
"""Offline comparison of the current estimator against an existing recorder journal.

No network, no DB writes, no passenger/vehicle-level coordinates in output.
This measures behavioral changes, not accuracy against verified actual arrivals.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3

from eta_recorder import estimate, stamp


def replay(path):
    changes = Counter()
    routes = {}
    original_eta_count = candidate_eta_count = skipped = 0
    with sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True) as db:
        for kind, key, raw in db.execute(
            "SELECT kind,key,data FROM events WHERE kind IN ('route','forecast') ORDER BY id"
        ):
            f = json.loads(raw)
            if kind == 'route':
                routes[key] = f['rows']
                continue
            route = routes.get(f.get('trip_id'))
            if not route or not f.get('target'):
                skipped += 1
                continue
            candidate = estimate(f['gps'], route, f['target'],
                                 stamp(f['estimated_at']), f.get('template', False))
            changes[f["status"] + ' -> ' + candidate["status"]] += 1
            original_eta_count += 'eta' in f
            candidate_eta_count += 'eta' in candidate
    return {'evaluated': sum(changes.values()), 'not_replayable': skipped,
            'original_eta_count': original_eta_count, 'candidate_eta_count': candidate_eta_count,
            'status_changes': dict(changes),
            'note': 'Behavioral replay only; no independent actual-arrival labels used.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('journal', help='Existing events.sqlite recording')
    print(json.dumps(replay(parser.parse_args().journal), indent=2, sort_keys=True))
