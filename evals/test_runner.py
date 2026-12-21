import unittest
from evals.runner import evaluate

class GateTests(unittest.TestCase):
    def setUp(self):
        self.cases = [{"id":"a","expected":{"verified":False}}]
    def test_pass(self):
        self.assertEqual(evaluate(self.cases,{"a":{"verified":False}})["passed"],1)
    def test_wrong(self):
        self.assertEqual(evaluate(self.cases,{"a":{"verified":True}})["passed"],0)
    def test_missing(self):
        self.assertEqual(evaluate(self.cases,{})["passed"],0)
    def test_type(self):
        self.assertEqual(evaluate(self.cases,{"a":{"verified":0}})["passed"],0)
    def test_extra(self):
        with self.assertRaises(ValueError):
            evaluate(self.cases,{"unknown":{}})
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            evaluate(self.cases*2,{})
