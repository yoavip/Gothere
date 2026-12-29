import datetime as dt
import pathlib
import tempfile
import unittest
from eta_replay import replay
from eta_recorder import Journal, bracket, bracket_reason, estimate, match_trip, eligible, resolve_start, project, stamp, summarize

def row(i,lat,lon,t):
    return {'id':i,'stop_sequence':i,'gtfs_stop__lat':lat,'gtfs_stop__lon':lon,
            'arrival_time':t,'departure_time':t,'gtfs_ride_id':12,
            'gtfs_ride__start_time':'2026-12-22T22:00:00+00:00',
            'gtfs_route__operator_ref':3,'gtfs_route__line_ref':123,
            'gtfs_ride__journey_ref':'GTFS-12','gtfs_route__date':'2026-12-23'}
S=[row(0,32,35,'2026-12-22T22:00:00+00:00'),
   row(1,32.02,35,'2026-12-22T22:20:00+00:00'),
   row(2,32.04,35,'2026-12-22T22:40:00+00:00'),
   row(3,32.06,35,'2026-12-22T23:00:00+00:00')]
G={'lat':32.03,'lon':35.,'recorded_at':'2026-12-22T22:35:00+00:00','line_ref':'123','operator_ref':'3','journey_ref':'SIRI-12','scheduled_start':'2026-12-22T22:00:00+00:00'}
class Tests(unittest.TestCase):
    def test_match(self):
        self.assertIs(match_trip(G,[S[2]]),S[2]);self.assertIsNone(match_trip(G,[S[2],dict(S[2],gtfs_ride_id=13)]))
    def test_eligible(self):
        self.assertTrue(eligible(S[2]));self.assertFalse(eligible(S[1]))
    def test_missing_trip_start_recovers_from_exact_ride_origin(self):
        target=dict(S[1],gtfs_ride__start_time=None)
        self.assertFalse(eligible(target))
        r=resolve_start(target,S)
        self.assertEqual(r['gtfs_ride__start_time'],S[0]['departure_time'])
        self.assertEqual(r['start_time_source'],'same_gtfs_ride_origin_departure')
        self.assertTrue(eligible(r,20))
        self.assertFalse(eligible(r,30))
        with self.assertRaises(ValueError):resolve_start(target,S[2:])
        with self.assertRaises(ValueError):resolve_start(target,[dict(x,gtfs_ride_id=44) for x in S])
    def test_eta(self):
        f=estimate(G,S,S[2],stamp('2026-12-22T22:36:00+00:00'))
        self.assertEqual(f['status'],'ok');self.assertAlmostEqual((stamp(f['eta'])-stamp('2026-12-22T22:45:00+00:00')).total_seconds(),0,places=2)
        self.assertAlmostEqual(f['schedule_delay_seconds'],300)
        f=estimate(G,S,S[2],stamp('2026-12-22T22:36:00+00:00'),True)
        self.assertIsNone(f['official_arrival']);self.assertIsNone(f['schedule_delay_seconds'])
    def test_eta_abstains_when_issuance_is_later_than_forecast(self):
        # At about 30 seconds before the stop, a 60-second-old GPS point
        # must not be translated into "arrives now".
        gps=dict(G,lat=32.0395,recorded_at='2026-12-22T22:39:00+00:00')
        f=estimate(gps,S,S[2],stamp('2026-12-22T22:40:00+00:00'))
        self.assertEqual(f['status'],'expired_prediction')
        self.assertNotIn('eta',f)
        self.assertIn('progress',f)
    def test_eta_rechecks_freshness_at_issuance(self):
        for t in ('2026-12-22T22:38:01+00:00','2026-12-22T22:34:59+00:00'):
            f=estimate(G,S,S[2],stamp(t))
            self.assertEqual(f['status'],'stale_or_future_observation')
            self.assertNotIn('eta',f)
    def test_projection(self):
        self.assertIsNone(project((31.5,35),S)[0])
    def test_bracket(self):
        before={'recorded_epoch':100,'progress':1.8,'target_progress':2,'cross_track_m':10,'distance_to_stop_m':500}
        after=dict(before,recorded_epoch=160,progress=2.2)
        self.assertEqual(bracket(before,after)['uncertainty_seconds'],60)
        self.assertIsNone(bracket(before,dict(after,recorded_epoch=300)))
        self.assertIsNone(bracket(before,dict(after,progress=1.5)))
        self.assertEqual(bracket_reason(before,dict(after,cross_track_m=152)),'cross_track')
        self.assertEqual(bracket_reason(dict(before,trip_id='1'),dict(after,trip_id='2')),'different_geometry')
        self.assertEqual(bracket_reason(dict(before,target={'id':1}),dict(after,target={'id':2})),'different_target')
        self.assertTrue(bracket(dict(before,template=True),dict(after,template=True))['template_geometry'])
    def test_summary_separates_samples_and_trips(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(pathlib.Path(d)/'test.sqlite')
            j.add('run','config',{'pairs':[['123','456'],['999','888']]})
            f={'key':'123:456:3:7:trip','status':'ok','eta':'2026-12-22T22:40:00+00:00','template':True}
            j.add('forecast',f['key'],f);j.add('forecast',f['key'],f)
            r=summarize(j);p=r['coverage_by_pair']['123:456']
            self.assertEqual(p['eta_samples'],2)
            self.assertEqual(p['eta_trip_keys'],1)
            self.assertEqual(p['template_eta_samples'],2)
            self.assertEqual(r['errors_by_horizon_minutes'],{})
            self.assertEqual(r['coverage_by_pair']['999:888']['eta_samples'],0)
            j.close()
    def test_replay_uses_only_already_recorded_route(self):
        with tempfile.TemporaryDirectory() as d:
            path=pathlib.Path(d)/'test.sqlite'
            j=Journal(path)
            f={'trip_id':'12','target':S[2],'gps':G,'status':'ok',
               'eta':'2026-12-22T22:45:00+00:00','estimated_at':'2026-12-22T22:36:00+00:00'}
            j.add('forecast','trip',f)
            j.add('route','12',{'rows':S})
            j.add('forecast','trip',f)
            j.close()
            r=replay(path)
            self.assertEqual(r['not_replayable'],1)
            self.assertEqual(r['evaluated'],1)
            self.assertEqual(r['status_changes'],{'ok -> ok':1})
    def test_journal_resume(self):
        with tempfile.TemporaryDirectory() as d:
            path=pathlib.Path(d)/'events.sqlite'
            j=Journal(path);j.add('tick','minute',{'index':0});j.close()
            j=Journal(path);self.assertEqual(j.latest('tick','minute')['index'],0);j.add('tick','minute',{'index':1});self.assertEqual(j.count('tick'),2);j.close()
if __name__=='__main__':unittest.main()
