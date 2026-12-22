"""Opt-in diagnostic only; no production wiring or bulk ingestion."""
import json
import re
import urllib.request
from datetime import datetime, timezone

SOURCES = {
    "stride-lite": "https://d2uqtzxw09mygh.cloudfront.net/status",
    "open-bus-raw": "https://open-bus-siri-requester.hasadna.org.il/daemon_status.json",
}

def probe(name, url):
    with urllib.request.urlopen(url, timeout=15) as response:
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("response too large")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("expected JSON object")
        result = {"source": name, "http": response.status, "keys": sorted(data)}
        if name == "open-bus-raw":
            sid = data.get("last_snapshot_id")
            if not isinstance(sid, str) or not re.fullmatch(r"\d{4}/\d{2}/\d{2}/\d{2}/\d{2}", sid):
                raise ValueError("invalid snapshot ID")
            stamp = datetime.strptime(sid, "%Y/%m/%d/%H/%M").replace(tzinfo=timezone.utc)
            result.update(snapshot_id=sid, snapshot_age_seconds=(datetime.now(timezone.utc)-stamp).total_seconds())
        return result

if __name__ == "__main__":
    for name, url in SOURCES.items():
        try:
            print(json.dumps(probe(name, url)))
        except Exception as exc:
            print(json.dumps({"source": name, "error": str(exc)}))
