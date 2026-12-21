"""Opt-in unified MCP entrypoint; legacy server remains unchanged."""
from gateway import Gateway, TransitService
from databus_adapter import Databus
from server import get, delay_statistics
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
import os

def build_service(http):
    return TransitService(Gateway({"databus": Databus(http)}), {
        "dataset_schema": ("databus", "schema"),
        "dataset_query": ("databus", "query"),
    })

service = build_service(get)
mcp = FastMCP("GoThere", host="0.0.0.0", port=int(os.getenv("PORT","10000")),
              stateless_http=True, json_response=True)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def capabilities() -> dict:
    """List configured transit capabilities; no implied live availability."""
    return {"providers":["databus"], "operations":list(service.routes),
            "unavailable":["plan_journey","live_arrivals"],
            "note":"GTFS scheduled; SIRI reported, not verified actual arrival."}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def dataset_schema(endpoint: str) -> dict:
    return service.query("dataset_schema", {"endpoint":endpoint})

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def dataset_query(endpoint: str, filters: dict[str,str], limit: int=100, offset: int=0) -> dict:
    result = service.query("dataset_query", {"endpoint":endpoint,"filters":filters,"limit":limit,"offset":offset})
    return {"provider":"databus","dataset":endpoint,
            "evidence_kind":"scheduled" if endpoint.startswith("gtfs_") else "provider_reported",
            **result}

mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))(delay_statistics)

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
