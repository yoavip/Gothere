import os, time, threading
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
        with urlopen(BASE+path+'?'+urlencode(params or {}),timeout=25) as r:
            raw=r.read(2_000_001)
            if len(raw)>2_000_000: raise ValueError('Response too large; narrow filters')
            return json.loads(raw)
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def stride_schema(endpoint:str)->dict:
    """Inspect official API parameters and response schema before querying."""
    if endpoint not in ALLOWED: raise ValueError('Unsupported dataset')
    spec=get('/openapi.json'); op=spec['paths']['/'+endpoint+'/list']['get']; schema=op['responses']['200']['content']['application/json']['schema']; ref=schema.get('items',{}).get('$ref','').split('/')[-1]
    return {'description':op.get('description'),'parameters':op['parameters'],'response':spec['components']['schemas'].get(ref,schema)}
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def stride_query(endpoint:str,filters:dict[str,str],limit:int=100,offset:int=0)->dict:
    """Query public transit records. First inspect stride_schema. GTFS is planned; SIRI is reported, not necessarily actual arrival."""
    if endpoint not in ALLOWED or not 1<=limit<=500 or not 0<=offset<=10000 or not filters: raise ValueError('Use supported dataset, filters and bounded pagination')
    spec=stride_schema(endpoint); allowed={p['name'] for p in spec['parameters']}; reserved={'limit','offset','get_count'}
    if set(filters)-(allowed-reserved): raise ValueError('Unknown or reserved filter')
    rows=get('/'+endpoint+'/list',{**filters,'limit':limit,'offset':offset})
    return {'rows':rows,'possibly_more':isinstance(rows,list) and len(rows)==limit,'offset':offset}
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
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
live_gateway = LiveGateway()
from databus_adapter import Databus
service = TransitService(Gateway({"databus": Databus(get)}), {
    "dataset_schema": ("databus", "schema"),
    "dataset_query": ("databus", "query"),
})

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def capabilities() -> dict:
    """Report configured GoThere providers and operations."""
    return {"providers":["databus","busbuzz"], "operations":list(service.routes)+["find_stops","scheduled_arrivals","when_to_leave","route_provider_status"] + (["plan_journey"] if os.getenv("FREEBUS_BASE_URL") else []),
            "live_position_providers":list(live_gateway.adapters), "live_position_modes":["fallback","compare","merge"],
            "route_planner": {"provider":"freebus","configured":bool(os.getenv("FREEBUS_BASE_URL")), "google_routes":"private_trial_only"},
            "unavailable":["autoto","live_arrivals"] + ([] if os.getenv("FREEBUS_BASE_URL") else ["plan_journey"])}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def dataset_schema(endpoint: str) -> dict:
    """Inspect a supported dataset."""
    return service.query("dataset_schema", {"endpoint":endpoint})

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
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
async def find_stops(query: str | None=None, lat: float | None=None, lon: float | None=None, radiusMeters: int | None=None) -> dict:
    """Find public transit stops using BusBuzz."""
    return await busbuzz_call("find_stops",locals())

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def scheduled_arrivals(stopCode: str, line: str | None=None, directionId: str | None=None, toStopCode: str | None=None, from_time: str | None=None, arriveBy: str | None=None) -> dict:
    """Scheduled departures only, not live predictions."""
    args = locals().copy()
    args["from"] = args.pop("from_time")
    return await busbuzz_call("get_next_arrivals",args)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def when_to_leave(stopCode: str, line: str, walkingMinutes: int, directionId: str | None=None, marginMinutes: int | None=None) -> dict:
    """Calculate departure from home based on scheduled bus times."""
    return await busbuzz_call("when_to_leave",locals())

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def live_vehicle_positions(line_ref: str, mode: str="compare") -> dict:
    """Fresh reported bus GPS by MOT line_ref (not public line number); fallback, compare or merge providers. No stop ETA. Per-provider latency, freshness, coverage and same-time agreement; accuracy requires ground truth."""
    return live_gateway.query(line_ref, mode)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def route_provider_status() -> dict:
    """Check live readiness, feed version and realtime health of the configured FreeBus engine."""
    return route_gateway.status()

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def plan_journey(origin: str, destination: str, depart_after: str | None=None, arrive_by: str | None=None, max_walk_meters: int=1000, max_transfers: int=4, results: int=3, modes: str | None=None) -> dict:
    """Door-to-door public transit itinerary. Coordinates lat,lon or stop:<GTFS ID>; exactly one ISO time anchor or neither. Modes GTFS codes, e.g. 2,3 (rail,bus). Walking may be estimated. Never infer live arrivals from schedule; check status and leg annotations."""
    return route_gateway.plan(origin,destination,depart_after,arrive_by,max_walk_meters,max_transfers,results,modes)


from google_routes import compute_routes as google_compute_routes
google_lock = threading.Lock()
google_last = 0.0

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def google_plan_journey(origin_lat: float, origin_lon: float, destination_lat: float, destination_lon: float, mode: str="TRANSIT", departure_time: str | None=None) -> dict:
    """Google route estimates, not verified live vehicle positions. Rate limited pilot."""
    global google_last
    quota_path = os.getenv("GOOGLE_QUOTA_DB")
    if quota_path:
        from google_quota import reserve
        with google_lock:
            usage = reserve(quota_path)
            return {**google_compute_routes(origin_lat, origin_lon, destination_lat, destination_lon, mode, departure_time), "quota": usage}
    # Preserve existing pilot until durable quota storage is provisioned.
    with google_lock:
        if time.monotonic()-google_last < 10:
            raise RuntimeError("Google pilot rate limit; retry later")
        google_last = time.monotonic()
        return google_compute_routes(origin_lat, origin_lon, destination_lat, destination_lon, mode, departure_time)

if __name__=='__main__': mcp.run(transport='streamable-http')
