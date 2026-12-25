import unittest
from unittest.mock import patch
import pilot_feedback as p

class FeedbackTests(unittest.TestCase):
    def test_valid(self):
        p.validate(5,"accuracy","arrived",None,False)
    def test_invalid_rating(self):
        for rating in (0,6,True,"5"):
            with self.assertRaises(ValueError):
                p.validate(rating,"accuracy","arrived",None,False)
    def test_comment_consent(self):
        with self.assertRaises(ValueError):
            p.validate(3,"other","unknown","test",False)
    def test_auth(self):
        with patch.dict("os.environ",{"PILOT_INVITE_TOKEN":"x"*32}):
            p.authorize("x"*32,"PILOT_INVITE_TOKEN")
            with self.assertRaises(PermissionError):
                p.authorize("wrong","PILOT_INVITE_TOKEN")
    def test_missing_config(self):
        with patch.dict("os.environ",{"PILOT_INVITE_TOKEN":""}):
            with self.assertRaises(PermissionError):
                p.authorize("","PILOT_INVITE_TOKEN")

if __name__ == "__main__":
    unittest.main()
