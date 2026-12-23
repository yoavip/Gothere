import copy
import json
import unittest
from pathlib import Path
from evals.eta_benchmark.score import score, error_bounds
from evals.eta_benchmark.store import split_case

EXAMPLE=Path(__file__).parent/'evals/eta_benchmark/synthetic_example.json'

class Benchmark(unittest.TestCase):
    def setUp(self):self.case=json.loads(EXAMPLE.read_text())
    def test_many_versions_same_capture(self):
        r=score(self.case)
        self.assertEqual(r['arrival_span_s'],30)
        self.assertEqual(r['versions'][1]['verdict'],'internal_better_for_entire_interval')
        self.assertEqual(r['versions'][0]['verdict'],'indeterminate')
        self.assertTrue(r['synthetic'])
    def test_same_frozen_inputs(self):
        self.case['predictions'][1]['frozen_input_id']='other-input'
        self.assertEqual(score(self.case)['versions'][1]['status'],'different_frozen_input')
    def test_no_future_input(self):
        self.case['predictions'][1]['latest_input_received_at']='2026-01-01T10:00:01+02:00'
        self.assertEqual(score(self.case)['versions'][1]['status'],'future_input')
    def test_no_ambiguous_matches(self):
        self.case['match_status']='candidate'
        self.assertEqual(score(self.case)['status'],'unscorable_missing_or_ambiguous_evidence')
    def test_no_real_reference_without_permission(self):
        self.case['synthetic']=False
        self.assertEqual(score(self.case)['status'],'unscorable_reference_retention_not_authorized')
    def test_no_approximate_capture(self):
        self.case['capture_precision']='minute'
        self.assertEqual(score(self.case)['status'],'unscorable_capture_time_uncertain')
    def test_actual_not_forecast(self):
        self.case['arrival']['kind']='schedule'
        self.assertEqual(score(self.case)['status'],'unscorable_actual_kind')
    def test_private_store_rejects_synthetic_and_unauthorized(self):
        with self.assertRaises(ValueError):split_case(self.case)
        self.case.update(synthetic=False,source='reference',retention_basis='test permission')
        with self.assertRaises(ValueError):split_case(self.case)
        self.case['reference']['retention']='authorized'
        cap,base,runs=split_case(self.case)
        self.assertEqual(cap['capture_id'],base['capture_id'])
        self.assertEqual(len(runs),2)
        self.assertNotIn('predictions',base)
        self.case['reference']['ocr']='not allowed'
        with self.assertRaises(ValueError):split_case(self.case)
    def test_error_bounds(self):
        self.assertEqual(error_bounds(12,10,14),{'min_abs_error_s':0,'max_abs_error_s':2})
        self.assertEqual(error_bounds(8,10,14),{'min_abs_error_s':2,'max_abs_error_s':6})

if __name__=='__main__':unittest.main()
