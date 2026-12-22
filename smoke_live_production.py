"""Opt-in deployment check. Use a line_ref known active at the time of testing."""
import argparse
import asyncio
import json
import time
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
URL="https://databus-mcp.onrender.com/mcp"

async def run(line):
    begin=time.monotonic()
    async with asyncio.timeout(90):
        async with streamablehttp_client(URL) as (r,w,_):
            async with ClientSession(r,w) as session:
                await session.initialize()
                names={t.name for t in (await session.list_tools()).tools}
                assert "live_vehicle_positions" in names, "deployed live tool missing"
                result=await session.call_tool("live_vehicle_positions",{"line_ref":line,"mode":"merge"})
                assert not result.isError, "live MCP tool failed"
                data=result.structuredContent or json.loads(result.content[0].text)
                print(json.dumps({"total_seconds":round(time.monotonic()-begin,3),"result":data},indent=2))
                fresh=[p for p in data["providers"] if p["status"]=="fresh"]
                assert len(fresh)>=2, "fewer than two live delivery paths (line may not be active)"
                assert data["positions"], "no fresh positions"
                assert all(p["age_seconds"]<=data["max_age_seconds"] for p in data["positions"])
                assert data["comparisons"], "no confidently matched trip across providers"
                assert data["independent_upstream_count"]==1, "these paths share one upstream lineage"

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("line_ref",help="numeric MOT route reference, verify active trips first")
    asyncio.run(run(parser.parse_args().line_ref))
