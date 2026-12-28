import json
import os
import secrets
import unittest
import uuid
from unittest.mock import patch, Mock
import httpx
from starlette.applications import Starlette
from starlette.routing import Route
import pilot_api
from provider_capture import suppress_capture

SID = str(uuid.uuid4())
TOKEN = secrets.token_urlsafe(32)
EVENT = str(uuid.uuid4())

def fake_plan(origin, destination):
    assert suppress_capture.get()
    return {"status":"ok","provider":"google_routes","itineraries":[{"origin":origin,"destination":destination}]}

def fake_failure(origin, destination):
    raise RuntimeError("private exception")

class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        async def endpoint(request):
            return await pilot_api.handle(request, {"plan_journey":fake_plan})
        app=Starlette(routes=[Route("/api/v1/pilot/{action}",endpoint,methods=["POST"])])
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test")
        self.env=patch.dict(os.environ,{"PILOT_ENABLED":"1"})
        self.env.start()
        self.addCleanup(self.env.stop)
    async def asyncTearDown(self):
        await self.client.aclose()
    async def post(self, action, data, token=TOKEN):
        headers={"Authorization":"Bearer "+token} if token else {}
        return await self.client.post("/api/v1/pilot/"+action,json=data,headers=headers)
    async def test_missing_auth(self):
        with patch("pilot_feedback.submit") as submit:
            res=await self.post("feedback",{"session_id":SID,"rating":5,"category":"other"},None)
            self.assertEqual(res.status_code,401)
            submit.assert_not_called()
    async def test_disabled(self):
        with patch.dict(os.environ,{"PILOT_ENABLED":"0"}), patch("pilot_feedback.submit") as submit:
            res=await self.post("feedback",{"session_id":SID,"rating":5,"category":"other"})
            self.assertEqual(res.status_code,401)
            submit.assert_not_called()
    async def test_feedback_event_forwarded(self):
        with patch("pilot_feedback.submit",return_value={"status":"stored"}) as submit:
            res=await self.post("feedback",{"session_id":SID,"rating":4,"category":"accuracy","event_id":EVENT})
            self.assertEqual(res.status_code,200)
            self.assertEqual(submit.call_args.args[-1],EVENT)
    async def test_operation_correlation(self):
        with patch("pilot_feedback.reserve_operation",return_value=EVENT) as reserve, patch("pilot_feedback.finish_operation") as finish:
            res=await self.post("operation",{"session_id":SID,"operation":"plan_journey","arguments":{"origin":"private","destination":"private2"}})
            self.assertEqual(res.status_code,200)
            self.assertEqual(res.json()["event_id"],EVENT)
            reserve.assert_called_once_with(SID,TOKEN,"plan_journey")
            self.assertEqual(finish.call_args.args[2],EVENT)
            self.assertFalse(suppress_capture.get())
    async def test_reject_unknown_args(self):
        with patch("pilot_feedback.reserve_operation") as reserve:
            res=await self.post("operation",{"session_id":SID,"operation":"plan_journey","arguments":{"origin":"a","destination":"b","secret":"x"}})
            self.assertEqual(res.status_code,400)
            reserve.assert_not_called()
    async def test_auth_before_provider(self):
        with patch("pilot_feedback.reserve_operation",side_effect=PermissionError()), patch("pilot_feedback.finish_operation") as finish:
            res=await self.post("operation",{"session_id":SID,"operation":"plan_journey","arguments":{"origin":"a","destination":"b"}})
            self.assertEqual(res.status_code,401)
            finish.assert_not_called()
    async def test_provider_exception_is_redacted(self):
        with patch("pilot_feedback.reserve_operation",return_value=EVENT), patch("pilot_feedback.finish_operation") as finish:
            result=await pilot_api.run_operation({"plan_journey":fake_failure},SID,TOKEN,"plan_journey",{"origin":"a","destination":"b"})
            self.assertEqual(result,{"status":"provider_error","event_id":EVENT})
            self.assertEqual(finish.call_args.args[-2:],({},True))
    async def test_storage_failure(self):
        with patch("pilot_feedback.submit",side_effect=RuntimeError("private password")):
            res=await self.post("feedback",{"session_id":SID,"rating":5,"category":"other"})
            self.assertEqual(res.status_code,503)
            self.assertNotIn("password",res.text)
    async def test_body_limit(self):
        res=await self.post("feedback",{"comment":"x"*9000})
        self.assertEqual(res.status_code,413)


    async def test_mobile_page_headers(self):
        from pilot_page import page
        from starlette.requests import Request
        res=await page(Request({"type":"http","method":"GET","path":"/pilot","headers":[]}))
        self.assertEqual(res.status_code,200)
        self.assertEqual(res.headers["cache-control"],"no-store")
        self.assertIn("frame-ancestors 'none'",res.headers["content-security-policy"])
        self.assertIn("connect-src 'self'",res.headers["content-security-policy"])
        self.assertNotIn("__NONCE__",res.body.decode())
        self.assertNotIn("localStorage",res.body.decode())
