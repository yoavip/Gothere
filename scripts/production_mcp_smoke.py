"""External production MCP smoke test; no passenger data, no retries of paid calls."""
import asyncio
import json
import os
import time
from datetime import timedelta
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from jsonschema import Draft202012Validator

URL = os.getenv("MCP_URL", "https://databus-mcp.onrender.com/mcp")
EXPECTED = set("stride_schema stride_query delay_statistics capabilities dataset_schema dataset_query find_stops scheduled_arrivals when_to_leave live_vehicle_positions route_provider_status plan_journey google_plan_journey server_info live_arrivals interface_refresh_probe".split())
ARGS = {
    "capabilities": {}, "server_info": {}, "interface_refresh_probe": {}, "route_provider_status": {},
    "stride_schema": {"endpoint": "gtfs_stops"},
    "dataset_schema": {"endpoint": "gtfs_stops"},
    "delay_statistics": {"planned_actual_pairs": [["2026-01-01T10:00:00+02:00", "2026-01-01T10:01:00+02:00"]]},
    "find_stops": {"query": "מסעף בית קשת"},
    "scheduled_arrivals": {"stopCode": "52394"},
    "when_to_leave": {"stopCode": "52394", "line": "959", "walkingMinutes": 5},
    "live_vehicle_positions": {"line_ref": "14026", "mode": "fallback"},
    "live_arrivals": {"stopCode": "52394", "line": "959"},
    "plan_journey": {"origin": "32.718623,35.410537", "destination": "32.610,35.289", "results": 1},
    "google_plan_journey": {"origin_lat": 32.718623, "origin_lon": 35.410537, "destination_lat": 32.610, "destination_lon": 35.289, "alternatives": False},
}

def payload(result):
    if result.isError:
        raise RuntimeError("MCP tool returned isError")
    if result.structuredContent is not None:
        data = result.structuredContent
    else:
        data = json.loads(next(c.text for c in result.content if c.type == "text"))
    if isinstance(data, dict) and set(data) == {"result"} and isinstance(data["result"], dict):
        data = data["result"]
    return data

def check(data):
    if not isinstance(data, dict) or not data:
        raise ValueError("Expected nonempty object")
    for obj in (data, data.get("result", {}), data.get("result", {}).get("structuredContent", {}) if isinstance(data.get("result"), dict) else {}):
        if isinstance(obj, dict) and (obj.get("isError") or obj.get("status") in ("error", "failed", "unavailable", "not_configured", "quota_exceeded")):
            raise RuntimeError("Provider reported failure")

def check_route_provider_status(data):
    """Validate routing readiness; the top-level status describes FreeBus only."""
    if not isinstance(data, dict) or data.get("provider") != "freebus" or data.get("isError"):
        raise ValueError("Invalid FreeBus status response")
    planner = data.get("route_planner")
    if not isinstance(planner, dict):
        raise ValueError("Missing route_planner")
    google = planner.get("google_configuration")
    if not isinstance(google, dict):
        raise ValueError("Missing google_configuration")
    # Production smoke explicitly exercises Google, so it must be configured.
    if (google.get("configured") is not True
            or google.get("quota_storage_configured") is not True
            or planner.get("google_routes") != "configured"
            or google.get("isError")):
        raise RuntimeError("Required Google Routes provider is not configured")
    freebus_configured = planner.get("freebus_configured")
    if type(freebus_configured) is not bool:
        raise ValueError("Invalid FreeBus configuration flag")
    providers = planner.get("providers")
    expected = ["freebus", "google_routes"] if freebus_configured else ["google_routes"]
    if (not isinstance(providers, list) or providers != expected
            or planner.get("configured") is not True):
        raise ValueError("Inconsistent configured providers")
    enabled = google.get("automatic_selection_enabled")
    if type(enabled) is not bool:
        raise ValueError("Invalid automatic routing flag")
    automatic = "freebus" if freebus_configured else ("google_routes" if enabled else None)
    if (automatic is None or planner.get("automatic_provider") != automatic
            or planner.get("provider") != automatic):
        raise RuntimeError("Automatic routing is not configured consistently")
    status = data.get("status")
    if status == "not_configured" and not freebus_configured:
        return ["Optional FreeBus is not configured; Google Routes configuration is present (not a live probe)."]
    if status != "ready" or not freebus_configured:
        raise RuntimeError("FreeBus readiness failure or inconsistent status")
    return []


def check_tool(name, data):
    if name == "route_provider_status":
        return check_route_provider_status(data)
    check(data)
    if name in ("google_plan_journey", "plan_journey"):
        # Only explicit, valid empty-route outcomes are nontechnical failures.
        # Unknown statuses (including quota and provider errors) must fail.
        status = data.get("status")
        key = "routes" if name == "google_plan_journey" else "itineraries"
        empty_status = "no_routes" if name == "google_plan_journey" else "no_matching_itinerary"
        routes = data.get(key)
        # Automatic planning may preserve Google's no_routes response.
        allowed_empty = (empty_status,) if name == "google_plan_journey" else (empty_status, "no_routes")
        if status == "ok" and isinstance(routes, list) and routes:
            return []
        if status in allowed_empty and routes == []:
            return ["No matching route for the smoke input; not proof of passenger journey success."]
        raise RuntimeError("Journey provider failure or malformed result")
    return []


async def run():
    report = {"url": URL, "checks": [], "missing": [], "unexpected": []}
    failed = False
    try:
        async with streamablehttp_client(URL, timeout=timedelta(seconds=60), sse_read_timeout=timedelta(seconds=120)) as (read, write, _):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=120)) as session:
                await session.initialize()
                report["initialize"] = "pass"
                tools = {}
                cursor = None
                while True:
                    page = await session.list_tools(cursor=cursor)
                    tools.update({t.name: t for t in page.tools})
                    cursor = page.nextCursor
                    if not cursor:
                        break
                report["missing"] = sorted(EXPECTED - tools.keys())
                report["unexpected"] = sorted(tools.keys() - EXPECTED)
                failed |= bool(report["missing"] or report["unexpected"])
                report["schemas"] = {name: tool.inputSchema for name, tool in tools.items()}
                expected_sha = os.getenv("EXPECTED_SHA")
                for name in ["server_info", "capabilities"] + sorted(EXPECTED - {"server_info", "capabilities", "stride_query", "dataset_query"}) + ["stride_query", "dataset_query"]:
                    start = time.monotonic()
                    row = {"tool": name}
                    try:
                        tool = tools[name]
                        Draft202012Validator.check_schema(tool.inputSchema)
                        if name.endswith("_query"):
                            schema = results[name.replace("_query", "_schema")]
                            names = {p["name"] for p in schema["parameters"]}
                            key = next(k for k in ("code", "stop_code", "stop_id") if k in names)
                            args = {"endpoint": "gtfs_stops", "filters": {key: "52394"}, "limit": 1}
                        else:
                            args = ARGS[name]
                        Draft202012Validator(tool.inputSchema).validate(args)
                        data = payload(await session.call_tool(name, args))
                        warnings = check_tool(name, data)
                        if warnings:
                            row["warnings"] = warnings
                        results[name] = data
                        if name == "server_info":
                            report["deployment"] = data.get("git_commit")
                            if expected_sha and data.get("git_commit") != expected_sha:
                                raise RuntimeError("Deployment SHA mismatch")
                            if set(data.get("tools", [])) != set(tools):
                                raise RuntimeError("Registered tools mismatch")
                        if name == "interface_refresh_probe":
                            fingerprint = data["interface_fingerprint"]
                            if data["refresh_required"] is not None or not data["refresh_recommended"]:
                                raise RuntimeError("Probe must report unknown without client evidence")
                            if fingerprint != results["server_info"]["interface_fingerprint"]:
                                raise RuntimeError("Probe and discovery fingerprints disagree")
                            for probe_args, expected in (
                                ({"client_fingerprint": fingerprint, "client_tools": list(tools)}, False),
                                ({"client_fingerprint": "sha256:" + "0" * 64}, True),
                                ({"client_tools": sorted(set(tools) - {"interface_refresh_probe"})}, True),
                                ({"client_tools": list(tools)}, None),
                            ):
                                Draft202012Validator(tool.inputSchema).validate(probe_args)
                                probe = payload(await session.call_tool(name, probe_args))
                                if probe["refresh_required"] is not expected:
                                    raise RuntimeError("Unexpected refresh decision: " + str(probe))
                        row["status"] = "pass"
                    except Exception as exc:
                        failed = True
                        row.update(status="fail", error=type(exc).__name__, detail=str(exc)[:300])
                    row["elapsed_ms"] = round((time.monotonic()-start)*1000)
                    report["checks"].append(row)
                    print(json.dumps(row, ensure_ascii=False), flush=True)
    except Exception as exc:
        failed = True
        report["connection_error"] = type(exc).__name__ + ": " + str(exc)[:300]
    finally:
        with open("mcp-smoke-report.json", "w") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
    return int(failed)

results = {}
if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
