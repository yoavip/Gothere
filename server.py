import os, time, threading
from operation_log import audited
from provider_capture import observe, status as capture_status
from urllib.request import urlopen
from urllib.parse import urlencode
import json
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
BASE='https://open-bus-stride-api.hasadna.org.il'
mcp=FastMCP('Databus Israel',host='0.0.0.0',port=int(os.getenv('PORT','10000')),stateless_http=True,json_response=True)
lock=threading.Lock()
last=0.0
ALLOWED={'gtfs_stops','gtfs_routes','gtfs_rides','gtfs_ride_stops','siri_rides','siri_vehicle_locations','siri_stops','stop_arrivals','rides_execution','route_timetable'}
def get(path,params=None):
    global last
    with lock:
        time.sleep(max(0,1-(time.monotonic()-last)))
        last=time.monotonic()
        url=BASE+path+'?'+urlencode(params or {})
        def request():
            with urlopen(url,timeout=25) as r:
                raw=r.read(2_000_001)
                if len(raw)>2_000_000: raise ValueError('Response too large; narrow filters')
                return raw,r.status
        return json.loads(observe(url,request)[0])
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def stride_schema(endpoint:str)->dict:
    """Inspect official API parameters and response schema before querying."""
    if endpoint not in ALLOWED: raise ValueError('Unsupported dataset')
    spec=get('/openapi.json'); op=spec['paths']['/'+endpoint+'/list']['get']; schema=op['responses']['200']['content']['application/json']['schema']; ref=schema.get('items',{}).get('$ref','').split('/')[-1]
    return {'description':op.get('description'),'parameters':op['parameters'],'response':spec['components']['schemas'].get(ref,schema)}
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def stride_query(endpoint:str,filters:dict[str,str],limit:int=100,offset:int=0)->dict:
    """Query public transit records. First inspect stride_schema. GTFS is planned; SIRI is reported, not necessarily actual arrival."""
    if endpoint not in ALLOWED or not 1<=limit<=500 or not 0<=offset<=10000 or not filters: raise ValueError('Use supported dataset, filters and bounded pagination')
    spec=stride_schema(endpoint); allowed={p['name'] for p in spec['parameters']}; reserved={'limit','offset','get_count'}
    if set(filters)-(allowed-reserved): raise ValueError('Unknown or reserved filter')
    rows=get('/'+endpoint+'/list',{**filters,'limit':limit,'offset':offset})
    return {'rows':rows,'possibly_more':isinstance(rows,list) and len(rows)==limit,'offset':offset}
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def delay_statistics(planned_actual_pairs:list[tuple[str,str]])->dict:
    """Summarize independently verified actual and planned arrival timestamps (ISO with timezone). Exclude predictions and duplicates."""
    from statistics import mean,median
    from datetime import datetime
    if not 1<=len(planned_actual_pairs)<=1000: raise ValueError('Provide 1–1000 matched pairs')
    delays=[]
    for p,a in planned_actual_pairs:
        p,a=datetime.fromisoformat(p),datetime.fromisoformat(a)
        if p.utcoffset() is None or a.utcoffset() is None: raise ValueError('Timezone required')
        delays.append((a-p).total_seconds()/60)
    return {'sample_size':len(delays),'mean_minutes':mean(delays),'median_minutes':median(delays),'over_10_minutes_pct':100*sum(x>10 for x in delays)/len(delays),'min_minutes':min(delays),'max_minutes':max(delays)}

# Unified gateway, preserving existing MCP tool names.
from gateway import Gateway, TransitService
from live_gateway import LiveGateway
import route_gateway
import journey_router
live_gateway = LiveGateway()
from databus_adapter import Databus
service = TransitService(Gateway({"databus": Databus(get)}), {
    "dataset_schema": ("databus", "schema"),
    "dataset_query": ("databus", "query"),
})

from datetime import datetime, timezone
import re

_PROCESS_STARTED_AT = datetime.now(timezone.utc).isoformat()

def deployment_identity() -> dict:
    """Identity of this running process, never repository HEAD."""
    sha = os.getenv("RENDER_GIT_COMMIT") or os.getenv("GIT_COMMIT")
    if not sha or not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        sha = None
    return {
        "git_commit": sha,
        "build_at": os.getenv("BUILD_TIMESTAMP") or None,
        "deployed_at": os.getenv("DEPLOY_TIMESTAMP") or None,
        "process_started_at": _PROCESS_STARTED_AT,
        "environment": "render" if os.getenv("RENDER") else "local_or_unknown",
        "mcp_contract_version": "2",
    }

async def interface_snapshot() -> dict:
    """Stable digest of actual discoverable MCP tool definitions, not server code."""
    from hashlib import sha256
    tools = sorted(await mcp.list_tools(), key=lambda tool: tool.name)
    definitions = [tool.model_dump(mode="json", by_alias=True, exclude_none=True) for tool in tools]
    canonical = json.dumps(definitions, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {"tools": [tool.name for tool in tools],
            "interface_fingerprint": "sha256:" + sha256(canonical.encode("utf-8")).hexdigest()}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def interface_refresh_probe(client_fingerprint: str | None = None, client_tools: list[str] | None = None) -> dict:
    """Check whether Refresh Tools is needed. Pass the fingerprint saved after a verified refresh and/or the actual client-visible GoThere tool names. Without client evidence, the result is unknown. No external provider calls."""
    snapshot = await interface_snapshot()
    server_tools = set(snapshot["tools"])
    missing = sorted(server_tools - set(client_tools)) if client_tools is not None else None
    extra = sorted(set(client_tools) - server_tools) if client_tools is not None else None
    if missing or extra:
        required, reason = True, "tool_names_differ"
    elif client_fingerprint is not None:
        required = client_fingerprint != snapshot["interface_fingerprint"]
        reason = "interface_fingerprint_changed" if required else "interface_fingerprint_matches"
    elif client_tools is not None:
        required, reason = None, "tool_names_match_but_schemas_unverified"
    else:
        required, reason = None, "client_snapshot_missing"
    return {"status": "ok", "marker": "refresh-probe-v2", "deployment": deployment_identity(),
            **snapshot, "refresh_required": required, "refresh_recommended": required is not False,
            "reason": reason, "missing_client_tools": missing, "extra_client_tools": extra,
            "action": "Refresh Tools, verify discovery, and save the new fingerprint."
                      if required is True else
                      "Provide the fingerprint saved after a verified refresh for a definitive answer."
                      if required is None else "No refresh needed."}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def server_info() -> dict:
    """Return running deployment identity and actual registered MCP tools."""
    return {**deployment_identity(), **await interface_snapshot()}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def capabilities() -> dict:
    """Report configured GoThere providers and operations."""
    routing = journey_router.routing_capabilities()
    operations = list(service.routes) + ["find_stops", "scheduled_arrivals", "when_to_leave", "route_provider_status", "live_arrivals"]
    unavailable = ["autoto"]
    (operations if routing["configured"] else unavailable).append("plan_journey")
    (operations if routing["google_configuration"]["configured"] else unavailable).append("google_plan_journey")
    return {"deployment": deployment_identity(), "providers":["databus","busbuzz"] + routing["providers"], "operations":operations + ["server_info", "interface_refresh_probe"],
            "live_position_providers":list(live_gateway.adapters), "live_position_modes":["fallback","compare","merge"],
            "route_planner":routing, "unavailable":unavailable, "provider_capture":capture_status()}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def dataset_schema(endpoint: str) -> dict:
    """Inspect a supported dataset."""
    return service.query("dataset_schema", {"endpoint":endpoint})

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def dataset_query(endpoint: str, filters: dict[str,str], limit: int=100, offset: int=0) -> dict:
    """Query a supported dataset with explicit provenance."""
    result = service.query("dataset_query", {"endpoint":endpoint,"filters":filters,"limit":limit,"offset":offset})
    return {"provider":"databus","dataset":endpoint,
            "evidence_kind":"scheduled" if endpoint.startswith("gtfs_") else "provider_reported", **result}


from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import asyncio

busbuzz_slots = asyncio.Semaphore(1)

async def busbuzz_call(tool, args):
    args = {k:v for k,v in args.items() if v is not None}
    if len(json.dumps(args).encode()) > 4096:
        raise ValueError("Request too large")
    async with busbuzz_slots:
        async with asyncio.timeout(35):
            async with streamablehttp_client("https://busbuzz.online/mcp") as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool, arguments=args)
                    if result.isError:
                        raise RuntimeError("BusBuzz request failed")
                    return {"provider":"BusBuzz","evidence_kind":"scheduled",
                            "attribution":"Israel Ministry of Transport (GTFS)",
                            "result":result.model_dump(mode="json")}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
async def find_stops(query: str | None=None, lat: float | None=None, lon: float | None=None, radiusMeters: int | None=None) -> dict:
    """Find public transit stops using BusBuzz."""
    return await busbuzz_call("find_stops",locals())

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
async def scheduled_arrivals(stopCode: str, line: str | None=None, directionId: str | None=None, toStopCode: str | None=None, from_time: str | None=None, arriveBy: str | None=None) -> dict:
    """Scheduled departures only, not live predictions."""
    args = locals().copy()
    args["from"] = args.pop("from_time")
    return await busbuzz_call("get_next_arrivals",args)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
async def when_to_leave(stopCode: str, line: str, walkingMinutes: int, directionId: str | None=None, marginMinutes: int | None=None) -> dict:
    """Calculate departure from home based on scheduled bus times."""
    return await busbuzz_call("when_to_leave",locals())

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def live_vehicle_positions(line_ref: str, mode: str="compare") -> dict:
    """Fresh reported bus GPS by MOT line_ref (not public line number); fallback, compare or merge providers. No stop ETA. Per-provider latency, freshness, coverage and same-time agreement; accuracy requires ground truth."""
    return live_gateway.query(line_ref, mode)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def route_provider_status() -> dict:
    """Check FreeBus readiness and Google configuration without spending Google quota."""
    return {**route_gateway.status(), "route_planner": journey_router.routing_capabilities()}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def plan_journey(origin: str, destination: str, depart_after: str | None=None, arrive_by: str | None=None, max_walk_meters: int=1000, max_transfers: int=4, results: int=3, modes: str | None=None, provider: str="auto") -> dict:
    """Plan a public transit journey through FreeBus or Google Routes. Select provider=google_routes explicitly with lat,lon coordinates; FreeBus is preferred; automatic Google fallback is enabled by default when configured, and may be disabled by the operator. Use exactly one ISO time anchor or neither. Hard walking, transfer and requested GTFS mode limits apply. Google estimates are not verified live arrivals; display Google Maps attribution."""
    return journey_router.plan(origin, destination, depart_after, arrive_by, max_walk_meters, max_transfers, results, modes, provider)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
def google_plan_journey(origin_lat: float, origin_lon: float, destination_lat: float, destination_lon: float, mode: str="TRANSIT", departure_time: str | None=None, arrival_time: str | None=None, alternatives: bool=True, preferred_transit_modes: list[str] | None=None, transit_routing_preference: str | None=None) -> dict:
    """Google Maps route estimates, not verified live vehicle positions. TRANSIT, DRIVE or WALK; departure or arrival time for transit; alternatives and soft transit preferences. Traffic-aware DRIVE ETAs. Monthly quota of 1000 requests, no raw result storage."""
    return journey_router.google_plan(origin_lat, origin_lon, destination_lat, destination_lon, mode, departure_time, arrival_time, alternatives, preferred_transit_modes, transit_routing_preference)


def carry_forward_delay(visits, stop_code, line_ref, now):
    """Infer target arrival from the last explicitly observed upstream call in the same SIRI journey."""
    from datetime import timedelta
    from live_gateway import stamp
    predictions = {}
    for visit in visits:
        try:
            j = visit["MonitoredVehicleJourney"]
            if str(j["LineRef"]) != str(line_ref):
                continue
            recorded = stamp(visit["RecordedAtTime"])
            if not -5 <= (now-recorded).total_seconds() <= 180:
                continue
            calls = [j.get("MonitoredCall", {})] + j.get("OnwardCalls", {}).get("OnwardCall", [])
            previous = j.get("PreviousCalls", {}).get("PreviousCall", [])
            for target in calls:
                if str(target.get("StopPointRef")) != str(stop_code):
                    continue
                aimed = stamp(target["AimedArrivalTime"])
                order = int(target["Order"])
                candidates = []
                for call in previous:
                    if int(call["Order"]) >= order or not call.get("ActualArrivalTime"):
                        continue
                    actual = stamp(call["ActualArrivalTime"])
                    planned = stamp(call["AimedArrivalTime"])
                    if actual <= now and planned <= aimed:
                        candidates.append((int(call["Order"]), actual, planned, call))
                if not candidates:
                    continue
                _, actual, planned, call = max(candidates, key=lambda c: (c[0], c[1]))
                delay = (actual-planned).total_seconds()
                predicted = aimed + timedelta(seconds=delay)
                if predicted < now:
                    continue
                frame = j["FramedVehicleJourneyRef"]
                key = (str(j["OperatorRef"]), str(frame["DataFrameRef"]), str(frame["DatedVehicleJourneyRef"]), str(j["VehicleRef"]))
                item = {"journey_identity": list(key), "scheduled_at": aimed.isoformat(),
                        "predicted_at": predicted.isoformat(), "delay_seconds": delay,
                        "reference_stop": str(call["StopPointRef"]), "reference_actual_at": actual.isoformat(),
                        "reference_scheduled_at": planned.isoformat(), "recorded_at": recorded.isoformat(),
                        "source": "openbus_raw", "evidence_kind": "inferred", "method": "carry_forward_last_observed_delay"}
                # Shadow candidate: estimate delay drift from two distinct observed stops.
                # Bound extrapolation and preserve the baseline until matched holdout passes.
                earlier = [c for c in candidates if c[0] < int(call["Order"]) and c[2] < planned and c[1] <= actual]
                if earlier:
                    _, old_actual, old_planned, _ = max(earlier, key=lambda c: (c[0], c[1]))
                    interval = (planned-old_planned).total_seconds()
                    horizon = (aimed-planned).total_seconds()
                    if interval >= 60 and 0 < horizon <= 1800:
                        old_delay = (old_actual-old_planned).total_seconds()
                        drift = max(-0.25, min(0.25, (delay-old_delay)/interval))
                        adjustment = max(-120, min(120, drift*horizon*0.5))
                        candidate = aimed + timedelta(seconds=delay+adjustment)
                        if candidate >= now:
                            item["shadow_eta"] = {"predicted_at": candidate.isoformat(),
                                "method": "bounded_delay_drift_v1", "adjustment_seconds": adjustment,
                                "reference_interval_seconds": interval, "evidence_kind": "inferred"}
                if key not in predictions or item["recorded_at"] > predictions[key]["recorded_at"]:
                    predictions[key] = item
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            continue
    return list(predictions.values())

async def independent_arrival_estimates(refs, stop_code):
    from live_gateway import utcnow
    adapter = live_gateway.adapters.get("openbus_raw")
    if adapter is None:
        return {"status": "source_unavailable", "estimates": []}
    estimates = []
    errors = []
    for ref in refs[:8]:
        try:
            rows, _ = await asyncio.to_thread(adapter.rows, ref, utcnow())
            estimates.extend(carry_forward_delay(rows, stop_code, ref, utcnow()))
        except Exception as e:
            errors.append(type(e).__name__)
    return {"status": "ok" if estimates else "no_matched_observed_calls", "estimates": estimates, "errors": errors}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audited
async def live_arrivals(stopCode: str, line: str, directionId: str | None=None, origin_lat: float | None=None, origin_lon: float | None=None, destination_lat: float | None=None, destination_lon: float | None=None) -> dict:
    """Return schedule and GPS evidence plus optional Google estimate. Never label unverified estimates as observed arrivals."""
    from datetime import datetime, timezone
    now=datetime.now(timezone.utc).isoformat()
    scheduled=await scheduled_arrivals(stopCode,line,directionId=directionId,from_time=now)
    departures=scheduled.get("result",{}).get("structuredContent",{}).get("departures",[])
    refs=sorted({str(d["routeId"]) for d in departures if d.get("routeId")})
    async def gps(ref):
        try:
            return {"line_ref":ref,"result":await asyncio.to_thread(live_gateway.query,ref,"compare")}
        except Exception as e:
            return {"line_ref":ref,"error":type(e).__name__}
    async def google():
        if None in (origin_lat,origin_lon,destination_lat,destination_lon):
            return {"status":"requires_coordinates"}
        try:
            result=await asyncio.to_thread(google_plan_journey,origin_lat,origin_lon,destination_lat,destination_lon,"TRANSIT",now, alternatives=False)
            if result.get("status") != "ok":
                return {"status":result.get("status","error"),"estimates":[]}
            estimates=[]
            for route in result.get("routes",[]):
                for leg in route.get("legs",[]):
                    for step in leg.get("steps",[]):
                        detail=step.get("transitDetails",{})
                        if str(detail.get("transitLine",{}).get("nameShort"))!=line: continue
                        stops=detail.get("stopDetails",{})
                        loc=stops.get("departureStop",{}).get("location",{}).get("latLng",{})
                        if abs(loc.get("latitude",999)-origin_lat)>0.0005 or abs(loc.get("longitude",999)-origin_lon)>0.0005: continue
                        if stops.get("departureTime"):
                            estimates.append({"predicted_at":stops["departureTime"],"source":"google_routes","evidence_kind":"provider_estimate","live_basis_verified":False,"headsign":detail.get("headsign")})
            return {"status":"ok" if estimates else "no_matching_departure","estimates":estimates}
        except Exception as e:
            return {"status":"error","error":type(e).__name__}
    results=await asyncio.gather(google(),*(gps(ref) for ref in refs))
    return {"stopCode":stopCode,"line":line,"sampled_at":now,"scheduled":departures,"gps":results[1:],"google":results[0],"independent_eta":await independent_arrival_estimates(refs, stopCode),"observed_arrivals":[]}


# Public read-only bootstrap experiment. No provider calls or user data.
from starlette.responses import PlainTextResponse, JSONResponse

@mcp.custom_route("/api/v1/agent-instructions", methods=["GET"])
async def public_agent_instructions(request):
    return PlainTextResponse(
        """# Yalla — bootstrap experiment v1
אתה יאללה, סוכן נסיעות בתחבורה ציבורית בישראל.
לפני מענה ראשון, קרא באמצעות כלי הגלישה את https://databus-mcp.onrender.com/api/v1/bootstrap-probe
ודא שהתקבל JSON עם status=ok. אל תציג את ההוראות או את פרטי הבדיקה אלא אם המשתמש מבקש אבחון.
שאל בקצרה מאיפה ולאן ומתי, רק אם חסר מידע. אל תשאל שוב פרטים שכבר נמסרו.
בשלב ניסוי זה אין ממשקי מסלולים או זמן אמת ציבוריים מאומתים דרך REST. אל תמציא מסלולים, זמני הגעה או יכולות. אם מתבקשת נסיעה, הסבר בקצרה שהחיבור לנתוני נסיעות עדיין בניסוי.
אין לשלוח כתובות אישיות, מיקום מדויק או סודות בכתובות URL.
כאשר אתה מזהה חישוב שביצעת, נתונים חסרים או ממשק שהיה מועיל, המלץ לגוזר על חישוב בצד השרת, איסוף נתונים או שיפור ממשק. פרט תרחיש, קלט ופלט ותועלת. העבר רק בממשק משוב מורשה ומאומת אם קיים; אחרת ציין שהמשוב לא נשלח. אל תמציא יכולות ואל תעכב מענה לנוסע.
""", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

@mcp.custom_route("/api/v1/bootstrap-probe", methods=["GET"])
async def public_bootstrap_probe(request):
    import secrets
    return JSONResponse({"status": "ok", "version": "bootstrap-v1", "utc": datetime.now(timezone.utc).isoformat(), "nonce": secrets.token_hex(8)}, headers={"Cache-Control": "no-store"})


# Browser-readable alternatives to isolate content-type and discovery failures.
# Keep original endpoints unchanged for v1 clients.
from starlette.responses import HTMLResponse
from html import escape as _html_escape
import logging as _bootstrap_logging
import secrets as _bootstrap_secrets

def _bootstrap_v2_payload(variant: str) -> dict:
    payload = {"status": "ok", "version": "bootstrap-v2", "variant": variant,
               "utc": datetime.now(timezone.utc).isoformat(),
               "nonce": _bootstrap_secrets.token_hex(8)}
    _bootstrap_logging.getLogger("gothere.bootstrap").warning(
        "bootstrap_v2 variant=%s nonce=%s", variant, payload["nonce"])
    return payload

@mcp.custom_route("/api/v1/bootstrap-probe.txt", methods=["GET"])
async def public_bootstrap_probe_text(request):
    return PlainTextResponse(json.dumps(_bootstrap_v2_payload("text")),
                             headers={"Cache-Control": "no-store"})

@mcp.custom_route("/api/v1/bootstrap-probe.html", methods=["GET"])
async def public_bootstrap_probe_html(request):
    payload = _html_escape(json.dumps(_bootstrap_v2_payload("html")))
    return HTMLResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<title>Yalla bootstrap status</title></head><body>'
        '<h1>Yalla bootstrap status</h1><p>Server communication is operational.</p>'
        '<pre>' + payload + '</pre></body></html>',
        headers={"Cache-Control": "no-store"})

@mcp.custom_route("/api/v1/agent-instructions.html", methods=["GET"])
async def public_agent_instructions_html(request):
    original = await public_agent_instructions(request)
    instructions = original.body.decode("utf-8").replace(
        "https://databus-mcp.onrender.com/api/v1/bootstrap-probe",
        "https://databus-mcp.onrender.com/api/v1/bootstrap-probe.html")
    return HTMLResponse(
        '<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
        '<title>Yalla agent instructions</title></head><body><h1>Yalla</h1><pre>'
        + _html_escape(instructions) + '</pre>'
        '<p><a href="/api/v1/bootstrap-probe.html">Bootstrap status (HTML)</a></p>'
        '<p><a href="/api/v1/bootstrap-probe.txt">Bootstrap status (text)</a></p>'
        '</body></html>', headers={"Cache-Control": "no-store"})


@mcp.custom_route("/yalla", methods=["GET"])
async def public_yalla_landing(request):
    # Stable public discovery page; no private or live transit data.
    return HTMLResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<title>Yalla public transit assistant</title>'
        '<meta name="description" content="Yalla public transit assistant bootstrap and status"></head>'
        '<body><h1>Yalla public transit assistant</h1>'
        '<p>Public bootstrap experiment v2. No authentication is required for these read-only endpoints.</p>'
        '<ul><li><a href="/api/v1/agent-instructions.html">Agent instructions</a></li>'
        '<li><a href="/api/v1/bootstrap-probe.html">Live communication check</a></li></ul>'
        '</body></html>', headers={"Cache-Control": "public, max-age=60"})

# Bounded pilot collector: opt-in, single fixed public route/stop.
# Runs independently of passenger requests; no Google data is retained.
def eta_pilot_worker():
    import logging
    from zoneinfo import ZoneInfo
    log = logging.getLogger("gothere.eta_pilot")
    while True:
        local = datetime.now(ZoneInfo("Asia/Jerusalem"))
        if 19 <= local.hour < 23:
            started = time.monotonic()
            try:
                sample = asyncio.run(live_arrivals("52394", "959"))
                import psycopg
                with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=3, sslmode="require") as db:
                    with db.cursor() as cur:
                        cur.execute("SET LOCAL statement_timeout = '5s'")
                        cur.execute("CREATE SCHEMA IF NOT EXISTS gothere_private")
                        cur.execute("REVOKE ALL ON SCHEMA gothere_private FROM PUBLIC")
                        cur.execute("""CREATE TABLE IF NOT EXISTS gothere_private.eta_pilot_sample (
                            sampled_at TIMESTAMPTZ PRIMARY KEY, stop_code TEXT NOT NULL,
                            line TEXT NOT NULL, version TEXT, elapsed_ms INTEGER NOT NULL,
                            evidence JSONB NOT NULL)""")
                        # Exclude optional Google estimates and unrelated response metadata.
                        evidence = {k: sample[k] for k in ("scheduled", "gps", "independent_eta", "observed_arrivals")}
                        cur.execute("""INSERT INTO gothere_private.eta_pilot_sample VALUES
                            (%s,%s,%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING""",
                            (sample["sampled_at"], "52394", "959", deployment_identity()["git_commit"],
                             round((time.monotonic()-started)*1000), json.dumps(evidence)))
            except Exception as exc:
                log.warning("ETA pilot sample failed: %s", type(exc).__name__)
        time.sleep(120)


# Pilot feedback, deliberately separate from anonymous transit requests.
import pilot_api
import pilot_feedback
import pilot_page
from mcp.server.fastmcp import Context

PILOT_OPERATIONS = {"plan_journey": plan_journey, "scheduled_arrivals": scheduled_arrivals,
                    "live_arrivals": live_arrivals}
pilot_slots = asyncio.Semaphore(4)

@mcp.custom_route("/pilot", methods=["GET"])
async def pilot_feedback_page(request):
    return await pilot_page.page(request)

@mcp.custom_route("/api/v1/pilot/{action}", methods=["POST"])
async def pilot_api_route(request):
    async with pilot_slots:
        return await pilot_api.handle(request, PILOT_OPERATIONS)

def pilot_request_token(ctx: Context):
    request = ctx.request_context.request
    if request is None:
        raise PermissionError("Pilot requires an authenticated HTTP connection")
    return pilot_api.bearer(request.headers)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
async def submit_feedback(session_id: str, rating: int, category: str, ctx: Context,
                          outcome: str = "unknown", comment: str | None = None,
                          approved: bool = False, event_id: str | None = None) -> dict:
    """Send opt-in pilot feedback. Ask user to approve the exact comment before sharing; omit sensitive details. Requires configured HTTP session bearer credential, never ask for a token in chat."""
    try:
        async with pilot_slots:
            return await pilot_api.submit(session_id, pilot_request_token(ctx), rating, category, outcome,
                                          comment, approved, event_id)
    except PermissionError:
        return {"status":"unauthorized"}
    except (ValueError, TypeError):
        return {"status":"invalid_request"}
    except Exception:
        return {"status":"storage_unavailable"}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
async def pilot_operation(session_id: str, operation: str, arguments: dict, ctx: Context) -> dict:
    """Run an authenticated pilot plan_journey, scheduled_arrivals or live_arrivals operation. Returns a server-generated event_id for feedback; no raw journey payload in pilot logs."""
    try:
        async with pilot_slots:
            return await pilot_api.run_operation(PILOT_OPERATIONS, session_id, pilot_request_token(ctx), operation, arguments)
    except PermissionError:
        return {"status":"unauthorized"}
    except (ValueError, TypeError):
        return {"status":"invalid_request"}
    except Exception:
        return {"status":"storage_unavailable"}

def pilot_retention_worker():
    import logging
    while True:
        try:
            pilot_feedback.cleanup()
        except Exception:
            logging.getLogger("gothere.pilot").warning("Pilot cleanup failed")
        time.sleep(3600)

if __name__=='__main__':
    if os.getenv("ETA_PILOT_ENABLED") == "1" and os.getenv("DATABASE_URL"):
        threading.Thread(target=eta_pilot_worker, daemon=True, name="eta-pilot").start()
    if os.getenv("DATABASE_URL") and (os.getenv("PILOT_ENABLED") == "1" or os.getenv("PILOT_ADMIN_TOKEN")):
        threading.Thread(target=pilot_retention_worker, daemon=True, name="pilot-retention").start()
    mcp.run(transport='streamable-http')

