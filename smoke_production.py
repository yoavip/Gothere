"""Verify deployed MCP capabilities, not just legacy availability."""
import asyncio
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

URL = "https://databus-mcp.onrender.com/mcp"

async def probe():
    async with streamablehttp_client(URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            required = {"stride_schema", "stride_query", "capabilities", "dataset_schema", "dataset_query", "live_vehicle_positions", "google_plan_journey"}
            if not required <= names:
                raise RuntimeError(f"Missing deployed tools: {required-names}")
            for name, args in [("capabilities", {}), ("dataset_schema", {"endpoint":"gtfs_stops"})]:
                result = await session.call_tool(name, arguments=args)
                if result.isError or not result.content:
                    raise RuntimeError(f"Failed {name}")
                print(name, "OK")
            result = await session.call_tool("google_plan_journey", arguments={"origin_lat":32.794,"origin_lon":34.9896,"destination_lat":32.6996,"destination_lon":35.3035,"mode":"TRANSIT"})
            if result.isError or not result.content:
                raise RuntimeError("Google pilot call failed")
            import json
            payload = result.structuredContent or json.loads(result.content[0].text)
            if not payload.get("routes"):
                raise RuntimeError("Google returned no routes")
            print("Google transit route OK")

async def main():
    for attempt in range(5):
        try:
            await asyncio.wait_for(probe(), timeout=75)
            return
        except Exception as exc:
            print(f"Attempt {attempt+1}: {type(exc).__name__}: {exc}", flush=True)
            if attempt == 4:
                raise
            await asyncio.sleep(20)

if __name__ == "__main__":
    asyncio.run(main())
