import unittest
from eta_floor import weighted_eta

class TestWeightedETA(unittest.TestCase):
    def test_raise(self):
        self.assertEqual(weighted_eta(1200,1200,10)["eta_seconds"],1500)
    def test_keep(self):
        self.assertEqual(weighted_eta(1800,1200,10)["eta_seconds"],1800)
    def test_missing_driving(self):
        self.assertEqual(weighted_eta(1200,None,10)["eta_seconds"],1200)
    def test_zero_stops(self):
        self.assertEqual(weighted_eta(100,200,0)["eta_seconds"],200)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            weighted_eta(100,200,-1)

if __name__ == "__main__":
    unittest.main()
