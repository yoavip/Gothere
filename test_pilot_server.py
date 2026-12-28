"""Check real MCP registration and context propagation; no network calls."""
import unittest
from unittest.mock import Mock, patch
from provider_capture import suppress_capture
import server
from live_gateway import LiveGateway

class PilotServer(unittest.IsolatedAsyncioTestCase):
    async def test_tool_registration(self):
        tools={t.name:t for t in await server.mcp.list_tools()}
        for name in ("submit_feedback","pilot_operation"):
            self.assertIn(name,tools)
            schema=tools[name].inputSchema
            self.assertNotIn("ctx",schema["properties"])
            self.assertNotIn("token",str(schema["properties"]).lower())
        self.assertIn("plan_journey",tools)
    async def test_missing_request_credential(self):
        ctx=Mock()
        ctx.request_context.request=None
        result=await server.submit_feedback("bad",3,"other",ctx)
        self.assertEqual(result["status"],"unauthorized")
    async def test_parallel_capture_context(self):
        gateway=LiveGateway(adapters={"a":Mock(),"b":Mock()})
        seen=[]
        def one(source,line):
            seen.append(suppress_capture.get())
            return {"source":source,"status":"no_fresh_data","positions":[]}
        token=suppress_capture.set(True)
        try:
            with patch.object(gateway,"one",side_effect=one):
                gateway.query("123","compare")
            self.assertEqual(seen,[True,True])
        finally:
            suppress_capture.reset(token)
