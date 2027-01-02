"""Synthetic end-to-end local HTTP/SSE smoke; no external passenger data."""
import asyncio, os, socket, subprocess, sys, time, httpx

async def smoke(base, admin):
    async with httpx.AsyncClient(timeout=5, trust_env=False) as c:
        for _ in range(50):
            try:
                r=await c.get(base+"status")
                if r.status_code==200: break
            except httpx.ConnectError: pass
            await asyncio.sleep(.1)
        else:
            raise RuntimeError("Local server failed to start")
        assert r.json()["configured"]
        reg=(await c.post(base+"devices/register",headers=admin,json={"consent":True})).json()
        auth={"Authorization":"Bearer "+reg["device_token"]}
        try:
            async with c.stream("GET",base+"notifications/stream",headers=auth) as stream:
                assert stream.status_code==200
                lines=stream.aiter_lines()
                assert await anext(lines)==": connected"
                await anext(lines)
                t=time.monotonic()
                resp=await c.post(base+"notifications/send",headers=admin,json={"device_id":reg["device_id"],"notification_id":"smoke","text":"בדיקה"})
                assert resp.status_code==200
                assert await asyncio.wait_for(anext(lines),2)=="id: smoke"
                assert await anext(lines)=="event: notification"
                assert "בדיקה" in await anext(lines)
                print("SSE local HTTP delivery latency ms:",round((time.monotonic()-t)*1000))
                assert (await c.post(base+"notifications/ack",headers=auth,json={"notification_id":"smoke"})).status_code==200
            await asyncio.sleep(.1)
            async with c.stream("GET",base+"notifications/stream",headers=auth) as stream:
                assert stream.status_code==200,stream.status_code
                assert await anext(stream.aiter_lines())==": connected"
        finally:
            assert (await c.post(base+"devices/revoke",headers=auth,json={})).status_code==200

if __name__=="__main__":
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
    env={**os.environ,"PORT":str(port),"YALLA_LIVE_ADMIN_TOKEN":"smoke-only-"+"x"*40,"ETA_PILOT_ENABLED":"0"}
    p=subprocess.Popen([sys.executable,"server.py"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        asyncio.run(smoke(f"http://127.0.0.1:{port}/api/v1/live/",{"Authorization":"Bearer "+env["YALLA_LIVE_ADMIN_TOKEN"]}))
    finally:
        p.terminate()
        p.wait(timeout=10)
