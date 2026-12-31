"""Integration tests only on a disposable localhost Postgres service."""
import asyncio
import os
import secrets
import unittest
import uuid
from unittest.mock import patch
import pilot_feedback as pf
import pilot_api
import httpx
from starlette.applications import Starlette
from starlette.routing import Route

TEST_URL="postgresql://pilot:pilot@127.0.0.1:5432/pilot_test"

@unittest.skipUnless(os.getenv("PILOT_TEST_DATABASE_URL")==TEST_URL, "disposable Postgres not configured")
class PilotPostgres(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import psycopg
        self.connect=psycopg.connect
        self.invite=secrets.token_urlsafe(32)
        self.admin=secrets.token_urlsafe(32)
        self.env=patch.dict(os.environ, {"DATABASE_URL":TEST_URL,"PILOT_ENABLED":"1",
            "PILOT_INVITE_TOKEN":self.invite,"PILOT_ADMIN_TOKEN":self.admin})
        self.env.start()
        self.addCleanup(self.env.stop)
        # Force test connectivity to the disposable service, not production. Production requires TLS.
        def test_connect(dsn, **kwargs):
            if dsn!=TEST_URL:
                raise AssertionError("Non-test database")
            kwargs["sslmode"]="disable"
            return self.connect(TEST_URL, **kwargs)
        self.mock=patch("psycopg.connect", side_effect=test_connect)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        with self.connect(TEST_URL,sslmode="disable") as db:
            db.execute("DROP SCHEMA IF EXISTS gothere_private CASCADE")
        async def scheduled(stopCode, line):
            return {"provider":"BusBuzz","evidence_kind":"scheduled",
                    "result":{"structuredContent":{"status":"ok","departures":[{"stop":stopCode,"line":line}]}}}
        async def fail(stopCode,line):
            raise RuntimeError("PRIVATE")
        async def endpoint(req):
            return await pilot_api.handle(req,{"scheduled_arrivals":scheduled,"live_arrivals":fail})
        app=Starlette(routes=[Route("/api/v1/pilot/{action}",endpoint,methods=["POST"])])
        self.http=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test")
    async def asyncTearDown(self):
        await self.http.aclose()
    async def post(self,action,token,body,expect=200):
        res=await self.http.post("/api/v1/pilot/"+action,json=body,headers={"Authorization":"Bearer "+token})
        self.assertEqual(res.status_code,expect,res.text)
        return res.json()
    async def start(self):
        return await self.post("start",self.invite,{"consent":True})
    async def test_round_trip_isolation_redaction_reopen_and_delete(self):
        await self.post("start",self.invite,{"consent":False},400)
        a,b=await self.start(),await self.start()
        event=await self.post("operation",a["session_token"],{"session_id":a["session_id"],
            "operation":"scheduled_arrivals","arguments":{"stopCode":"SENSITIVE-STOP","line":"SENSITIVE-LINE"}})
        fid={"session_id":a["session_id"],"rating":4,"category":"accuracy","event_id":event["event_id"]}
        await self.post("feedback",b["session_token"],fid,401)
        await self.post("feedback",b["session_token"],{**fid,"session_id":b["session_id"]},400)
        await self.post("feedback",a["session_token"],{**fid,"comment":"unapproved"},400)
        stored=await self.post("feedback",a["session_token"],fid)
        self.assertEqual(stored["status"],"stored")
        # Each call opens a new DB connection. This also verifies data can be read on a fresh app/client.
        await self.http.aclose()
        rows=await asyncio.to_thread(pf.export,self.admin)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["event_id"],event["event_id"])
        self.assertEqual(rows[0]["metadata"]["scheduled_count"],1)
        self.assertNotIn("SENSITIVE",str(rows))
        self.assertNotIn(a["session_token"],str(rows))
        with self.assertRaises(PermissionError):
            await asyncio.to_thread(pf.export,a["session_token"])
        await asyncio.to_thread(pf.revoke,a["session_id"],a["session_token"])
        self.assertEqual(await asyncio.to_thread(pf.export,self.admin),[])
        with self.connect(TEST_URL,sslmode="disable") as db:
            self.assertEqual(db.execute("SELECT count(*) FROM gothere_private.pilot_operation").fetchone()[0],0)
    async def test_failure_quota_and_retention(self):
        a=await self.start()
        result=await self.post("operation",a["session_token"],{"session_id":a["session_id"],"operation":"live_arrivals",
            "arguments":{"stopCode":"private","line":"private"}})
        self.assertEqual(result["status"],"provider_error")
        self.assertNotIn("PRIVATE",str(result))
        await self.post("feedback",a["session_token"],{"session_id":a["session_id"],"rating":2,"category":"other","event_id":result["event_id"]})
        with self.connect(TEST_URL,sslmode="disable") as db:
            db.execute("""INSERT INTO gothere_private.pilot_operation(event_id,session_id,operation,elapsed_ms,success,metadata)
                SELECT gen_random_uuid(),%s,'scheduled_arrivals',0,false,'{}'::jsonb FROM generate_series(1,99)""",(uuid.UUID(a["session_id"]),))
        await self.post("operation",a["session_token"],{"session_id":a["session_id"],"operation":"scheduled_arrivals","arguments":{"stopCode":"a","line":"b"}},400)
        with self.connect(TEST_URL,sslmode="disable") as db:
            db.execute("UPDATE gothere_private.pilot_session SET created_at=now()-interval '31 days' WHERE id=%s",(uuid.UUID(a["session_id"]),))
        await asyncio.to_thread(pf.cleanup)
        self.assertEqual(await asyncio.to_thread(pf.export,self.admin),[])
        with self.connect(TEST_URL,sslmode="disable") as db:
            self.assertEqual(db.execute("SELECT count(*) FROM gothere_private.pilot_operation").fetchone()[0],0)
