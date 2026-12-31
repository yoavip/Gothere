"""Verify production smoke's fail-closed cleanup and restart recheck without network."""
import unittest
from unittest.mock import patch
from scripts import pilot_smoke

SID = '12345678-1234-1234-1234-123456789012'
EVENTS = ['12345678-1234-1234-1234-123456789013','12345678-1234-1234-1234-123456789014']
SHA = 'a'*40

class PilotSmokeTest(unittest.TestCase):
    def test_smoke_rechecks_after_restart_and_revokes(self):
        rows = []
        calls = []
        revoked = False
        def post(action, key, data, expected=200):
            nonlocal revoked
            calls.append((action,expected))
            if action == 'start':
                return {'session_id':SID,'session_token':'session'} if data['consent'] else {}
            if action == 'operation':
                return {'status':'completed','event_id':EVENTS[len(rows)],'result':{
                    'scheduled':[{}],'gps':[{'result':{'providers':[{'status':'fresh','positions':[{}]}]}}],'result':{'structuredContent':{'departures':[{}]}}}}
            if action == 'feedback' and expected == 200:
                rows.append({'session_id':SID,'event_id':data['event_id'],'metadata':{'version':SHA,'status':'ok'},
                             'version':SHA,'success':True,'operation':'synthetic','elapsed_ms':1})
                return {'status':'stored'}
            if action == 'revoke':
                revoked = True
                return {'status':'deleted'}
            if action == 'export':
                return rows.copy() if not revoked else []
            return {}
        with patch.object(pilot_smoke,'post',side_effect=post), patch('builtins.input',return_value='') as restart:
            pilot_smoke.smoke('invite','admin',SHA)
        self.assertTrue(revoked)
        restart.assert_called_once()
        self.assertEqual(calls.count(('export',200)),3)
        self.assertIn(('feedback',401),calls)

    def test_smoke_revokes_when_provider_fails(self):
        calls=[]
        def post(action,key,data,expected=200):
            calls.append(action)
            if action=='start':
                return {'session_id':SID,'session_token':'session'}
            if action=='operation':
                return {'status':'provider_error'}
            if action=='revoke':
                return {'status':'deleted'}
            return []
        with patch.object(pilot_smoke,'post',side_effect=post), self.assertRaises(RuntimeError):
            pilot_smoke.smoke('invite','admin',SHA)
        self.assertIn('revoke',calls)
        self.assertEqual(calls[-1],'export')
