"""Domain operation registry. Remote providers remain disabled until authorized."""
AUTOTO_OPERATIONS = {
    "search_places":"search_places",
    "resolve_place":"get_place",
    "nearby_stops":"find_nearby_stops",
    "stop_details":"get_stop",
    "live_arrivals":"get_stop_arrivals",
    "arrival_geometry":"get_arrival_geometry",
    "nearby_arrivals":"get_nearby_arrivals",
    "plan_journey":"plan_trip",
    "journey_geometry":"get_trip_geometry",
    "departures":"list_departures",
}
DATABUS_OPERATIONS = {"dataset_schema":"schema","dataset_query":"query"}
# No guessed BusBuzz tool names: configure after verified discovery.
BUSBuzz_OPERATIONS = {}

def routes_for(provider, operations, discovered):
    missing = set(operations.values()) - set(discovered)
    if missing:
        raise ValueError("Missing authorized tools: " + ", ".join(sorted(missing)))
    return {domain:(provider, remote) for domain, remote in operations.items()}
