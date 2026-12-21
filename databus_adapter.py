"""Databus adapter with injectable HTTP transport and bounded queries."""
ALLOWED = frozenset("gtfs_stops gtfs_routes gtfs_rides gtfs_ride_stops siri_rides siri_vehicle_locations siri_stops stop_arrivals rides_execution route_timetable".split())

class Databus:
    def __init__(self, get):
        self.get = get

    def schema(self, endpoint):
        if endpoint not in ALLOWED:
            raise ValueError("Unsupported dataset")
        spec = self.get("/openapi.json", {})
        op = spec["paths"]["/"+endpoint+"/list"]["get"]
        schema = op["responses"]["200"]["content"]["application/json"]["schema"]
        ref = schema.get("items", {}).get("$ref", "").split("/")[-1]
        return {"description": op.get("description"), "parameters": op["parameters"],
                "response": spec["components"]["schemas"].get(ref, schema)}

    def query(self, endpoint, filters, limit=100, offset=0):
        if endpoint not in ALLOWED or not 1 <= limit <= 500 or not 0 <= offset <= 10000 or not filters:
            raise ValueError("Invalid bounded query")
        allowed = {p["name"] for p in self.schema(endpoint)["parameters"]}
        if set(filters) - (allowed - {"limit", "offset", "get_count"}):
            raise ValueError("Unknown or reserved filter")
        rows = self.get("/"+endpoint+"/list", {**filters, "limit":limit, "offset":offset})
        return {"rows":rows, "possibly_more":isinstance(rows,list) and len(rows)==limit, "offset":offset}

    def __call__(self, operation, arguments):
        if operation == "schema":
            return self.schema(**arguments)
        if operation == "query":
            return self.query(**arguments)
        raise ValueError("Unsupported Databus operation")
