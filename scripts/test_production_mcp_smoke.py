"""Regression fixtures for the production MCP smoke checker."""
import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch, mock_open
from scripts import production_mcp_smoke as smoke


def provider_response(freebus=False):
    auto = "freebus" if freebus else "google_routes"
    return {
        "provider": "freebus", "status": "ready" if freebus else "not_configured",
        "route_planner": {
            "provider": auto, "automatic_provider": auto, "configured": True,
            "providers": ["freebus", "google_routes"] if freebus else ["google_routes"],
            "freebus_configured": freebus, "google_routes": "configured",
            "google_configuration": {"configured": True, "quota_storage_configured": True,
                                     "automatic_selection_enabled": True},
        },
    }


class ProviderStatusTest(unittest.TestCase):
    def test_optional_absent_warns(self):
        warnings = smoke.check_tool("route_provider_status", provider_response())
        self.assertEqual(len(warnings), 1)
        self.assertIn("Optional FreeBus", warnings[0])

    def test_both_ready(self):
        self.assertEqual(smoke.check_tool("route_provider_status", provider_response(True)), [])

    def test_missing_google(self):
        data = provider_response(True)
        data["route_planner"]["google_configuration"]["configured"] = False
        with self.assertRaises(RuntimeError):
            smoke.check_tool("route_provider_status", data)

    def test_none_configured(self):
        data = provider_response()
        data["route_planner"].update(configured=False, providers=[], automatic_provider=None)
        data["route_planner"]["google_configuration"]["configured"] = False
        with self.assertRaises(RuntimeError):
            smoke.check_tool("route_provider_status", data)

    def test_quota_storage_missing(self):
        data = provider_response()
        data["route_planner"]["google_configuration"]["quota_storage_configured"] = False
        with self.assertRaises(RuntimeError):
            smoke.check_tool("route_provider_status", data)

    def test_no_automatic_provider(self):
        data = provider_response()
        data["route_planner"]["google_configuration"]["automatic_selection_enabled"] = False
        with self.assertRaises(RuntimeError):
            smoke.check_tool("route_provider_status", data)

    def test_freebus_error_not_suppressed(self):
        for status in ("unavailable", "invalid_configuration", "not_ready", "not_configured"):
            with self.subTest(status=status):
                data = provider_response(True)
                data["status"] = status
                with self.assertRaises(RuntimeError):
                    smoke.check_tool("route_provider_status", data)

    def test_malformed(self):
        for data in ({}, {"provider": "freebus", "status": "not_configured"},
                     dict(provider_response(), status=None), dict(provider_response(), isError=True)):
            with self.subTest(data=data), self.assertRaises((ValueError, RuntimeError)):
                smoke.check_tool("route_provider_status", data)

    def test_generic_errors_preserved(self):
        with self.assertRaises(RuntimeError):
            smoke.check_tool("capabilities", {"status": "not_configured"})

    def test_journey_errors_and_valid_empty(self):
        for name, key in (("google_plan_journey", "routes"), ("plan_journey", "itineraries")):
            for status in ("quota_unavailable", "quota_exhausted", "provider_quota_limited",
                           "invalid_provider_response", "unavailable", "not_configured", "provider_rejected"):
                with self.subTest(name=name, status=status), self.assertRaises(RuntimeError):
                    smoke.check_tool(name, {"status": status, key: []})
            self.assertEqual(smoke.check_tool(name, {"status": "ok", key: [{}]}), [])
            self.assertTrue(smoke.check_tool(name, {"status": "no_routes", key: []}))
            with self.assertRaises(RuntimeError):
                smoke.check_tool(name, {"status": "ok", key: []})


class SmokeReportTest(unittest.IsolatedAsyncioTestCase):
    async def test_report_warns_but_independent_journey_failure_is_red(self):
        names = {"server_info", "capabilities", "route_provider_status", "google_plan_journey",
                 "plan_journey", "stride_schema", "dataset_schema", "stride_query", "dataset_query"}
        for journey_status, expected_exit in (("ok", 0), ("quota_unavailable", 1)):
            replies = {
                "server_info": {"git_commit": "candidate", "tools": sorted(names)},
                "capabilities": {"configured": True},
                "route_provider_status": provider_response(),
                "google_plan_journey": {"status": journey_status, "routes": [{}] if journey_status == "ok" else []},
                "plan_journey": {"status": "ok", "itineraries": [{}]},
                "stride_schema": {"parameters": [{"name": "code"}]},
                "dataset_schema": {"parameters": [{"name": "code"}]},
                "stride_query": {"rows": []}, "dataset_query": {"rows": []},
            }

            class FakeSession:
                async def __aenter__(self):
                    return self
                async def __aexit__(self, *args):
                    return False
                async def initialize(self):
                    return None
                async def list_tools(self, cursor=None):
                    return SimpleNamespace(tools=[SimpleNamespace(name=n, inputSchema={"type": "object"})
                                                  for n in names], nextCursor=None)
                async def call_tool(self, name, args):
                    return SimpleNamespace(isError=False, structuredContent=replies[name])

            @asynccontextmanager
            async def fake_transport(*args, **kwargs):
                yield None, None, None

            handle = mock_open()
            with patch.object(smoke, "EXPECTED", names), patch.object(smoke, "results", {}), \
                    patch.object(smoke, "streamablehttp_client", fake_transport), \
                    patch.object(smoke, "ClientSession", lambda *a, **k: FakeSession()), \
                    patch.dict(smoke.os.environ, {"EXPECTED_SHA": "candidate"}), \
                    patch("builtins.open", handle):
                exit_code = await smoke.run()
            report = json.loads("".join(c.args[0] for c in handle().write.call_args_list))
            checks = {row["tool"]: row for row in report["checks"]}
            self.assertEqual(exit_code, expected_exit)
            self.assertEqual(checks["route_provider_status"]["status"], "pass")
            self.assertIn("Optional FreeBus", checks["route_provider_status"]["warnings"][0])
            self.assertEqual(checks["google_plan_journey"]["status"], "pass" if expected_exit == 0 else "fail")


if __name__ == "__main__":
    unittest.main()
