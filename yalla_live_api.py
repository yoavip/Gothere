"""Minimal, opt-in Yalla LIVE REST pilot. No provider calls or location logs."""
import asyncio
import hashlib
import hmac
import json
import math
import os
import secrets
import time
import uuid
from collections import deque
from datetime import datetime, timezone

from starlette.responses import JSONResponse, StreamingResponse

MAX_DEVICES = 32
MAX_ITEMS = 100
DEVICE_TTL = 24 * 3600
DATA_TTL = 3600
MAX_BODY = 4096

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def now_iso():
    return datetime.now(timezone.utc).isoformat()

class APIError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message

def require(condition, message="invalid_payload", status=400):
    if not condition:
        raise APIError(status, message)

def identifier(value):
    return isinstance(value, str) and 1 <= len(value) <= 64 and all(c.isascii() and (c.isalnum() or c in "-_") for c in value)

def number(value, low, high):
    return type(value) in (int, float) and low <= value <= high and math.isfinite(value)

class LivePilot:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.devices = {}

    def prune(self):
        t = self.clock()
        for did, device in list(self.devices.items()):
            if t - device["created"] >= DEVICE_TTL:
                device["changed"].set()
                del self.devices[did]
                continue
            for key in ("events", "notifications"):
                q = device[key]
                while q and t - q[0][0] >= DATA_TTL:
                    q.popleft()

    def admin(self, token):
        expected = os.getenv("YALLA_LIVE_ADMIN_TOKEN", "")
        require(len(expected) >= 32, "pilot_not_configured", 503)
        require(hmac.compare_digest(digest(token), digest(expected)), "unauthorized", 401)

    def device(self, token):
        self.prune()
        hashed = digest(token)
        for did, device in self.devices.items():
            if hmac.compare_digest(device["hash"], hashed):
                return did, device
        raise APIError(401, "unauthorized")

    def target(self, body):
        require(identifier(body.get("device_id")))
        device = self.devices.get(body["device_id"])
        require(device is not None, "device_not_found", 404)
        return device

    def register(self, body):
        require(set(body) == {"consent"} and body["consent"] is True, "consent_required")
        self.prune()
        require(len(self.devices) < MAX_DEVICES, "pilot_capacity", 429)
        token, did = secrets.token_urlsafe(32), uuid.uuid4().hex
        self.devices[did] = {"hash": digest(token), "created": self.clock(), "events": deque(maxlen=MAX_ITEMS), "notifications": deque(maxlen=MAX_ITEMS), "changed": asyncio.Event(), "streaming": False}
        return {"device_id": did, "device_token": token, "expires_in_seconds": DEVICE_TTL}

    def event(self, device, body):
        require(set(body) <= {"event_id", "type", "location", "bus_number", "line_number", "timestamp"})
        require(identifier(body.get("event_id")))
        require(body.get("type") in ("location", "boarded", "alighted"))
        loc = body.get("location")
        if body["type"] == "location":
            require(loc is not None, "location_required")
        if loc is not None:
            require(isinstance(loc, dict) and set(loc) <= {"latitude", "longitude", "accuracy_m"})
            require(number(loc.get("latitude"), -90, 90) and number(loc.get("longitude"), -180, 180))
            if "accuracy_m" in loc:
                require(number(loc["accuracy_m"], 0, 100000))
        for key in ("bus_number", "line_number"):
            if key in body:
                require(identifier(body[key]))
        if "timestamp" in body:
            stamp = body["timestamp"]
            require(isinstance(stamp, str) and len(stamp) <= 40)
            try:
                require(datetime.fromisoformat(stamp.replace("Z", "+00:00")).utcoffset() is not None)
            except ValueError:
                raise APIError(400, "invalid_timestamp")
        for _, prior in device["events"]:
            if prior["event_id"] == body["event_id"]:
                require({k:v for k,v in prior.items() if k != "received_at"} == body, "event_id_conflict", 409)
                return {"event_id": body["event_id"], "duplicate": True}
        device["events"].append((self.clock(), {**body, "received_at": now_iso()}))
        return {"event_id": body["event_id"], "duplicate": False}

    def publish(self, device, body):
        require(set(body) == {"device_id", "notification_id", "text"})
        require(identifier(body.get("notification_id")))
        value = body.get("text")
        require(isinstance(value, str) and 1 <= len(value.strip()) <= 500)
        for _, prior in device["notifications"]:
            if prior["notification_id"] == body["notification_id"]:
                require(prior["text"] == value, "notification_id_conflict", 409)
                return {"notification_id": body["notification_id"], "duplicate": True}
        require(len(device["notifications"]) < MAX_ITEMS, "notification_queue_full", 429)
        device["notifications"].append((self.clock(), {"notification_id": body["notification_id"], "text": value, "created_at": now_iso(), "acked": False}))
        device["changed"].set()
        return {"notification_id": body["notification_id"], "duplicate": False}

    def process(self, action, token, body):
        self.prune()
        if action in ("devices/register", "events/read", "notifications/send"):
            self.admin(token)
            if action == "devices/register":
                return self.register(body)
            device = self.target(body)
            if action == "events/read":
                require(set(body) == {"device_id"})
                return {"events": [v for _, v in device["events"]]}
            return self.publish(device, body)
        did, device = self.device(token)
        if action == "events":
            return self.event(device, body)
        if action == "notifications":
            return {"notifications": [{k:v for k,v in n.items() if k != "acked"} for _, n in device["notifications"] if not n["acked"]]}
        if action == "notifications/ack":
            require(set(body) == {"notification_id"} and identifier(body["notification_id"]))
            for _, notification in device["notifications"]:
                if notification["notification_id"] == body["notification_id"]:
                    notification["acked"] = True
                    return {"acknowledged": True}
            raise APIError(404, "notification_not_found")
        if action == "devices/revoke":
            require(not body)
            device["changed"].set()
            del self.devices[did]
            return {"revoked": True}
        raise APIError(404, "not_found")

    async def stream(self, did, device):
        """One authenticated SSE connection per device; replay unacked on reconnect."""
        sent = set()
        try:
            yield b": connected\n\n"
            while True:
                self.prune()
                if self.devices.get(did) is not device:
                    return
                device["changed"].clear()
                pending = [n for _, n in device["notifications"] if not n["acked"]]
                sent.intersection_update(n["notification_id"] for n in pending)
                for n in pending:
                    nid = n["notification_id"]
                    if nid not in sent:
                        sent.add(nid)
                        data = json.dumps({k:v for k,v in n.items() if k != "acked"}, ensure_ascii=False)
                        yield f"id: {nid}\nevent: notification\ndata: {data}\n\n".encode()
                try:
                    await asyncio.wait_for(device["changed"].wait(), timeout=15)
                except asyncio.TimeoutError:
                    yield b": heartbeat\n\n"
        finally:
            device["streaming"] = False

def response(data, status=200):
    return JSONResponse(data, status_code=status, headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

async def body_json(request):
    require(request.headers.get("content-type", "").split(";")[0].strip().lower() == "application/json", "json_required", 415)
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        require(len(raw) <= MAX_BODY, "payload_too_large", 413)
    try:
        def reject_constant(_):
            raise ValueError("nonfinite")
        data = json.loads(raw, parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise APIError(400, "invalid_json")
    require(isinstance(data, dict))
    return data

def install(mcp, pilot=None):
    pilot = pilot or LivePilot()
    actions = {"devices/register":"POST", "events":"POST", "events/read":"POST", "notifications":"GET", "notifications/stream":"GET", "notifications/send":"POST", "notifications/ack":"POST", "devices/revoke":"POST"}

    @mcp.custom_route("/api/v1/live/status", methods=["GET"])
    async def status(request):
        return response({"status":"ok", "version":"live-v1", "configured":len(os.getenv("YALLA_LIVE_ADMIN_TOKEN", "")) >= 32, "delivery":"sse_with_poll_fallback", "storage":"volatile", "data_ttl_seconds":DATA_TTL, "device_ttl_seconds":DEVICE_TTL})

    @mcp.custom_route("/api/v1/live/{action:path}", methods=["GET","POST"])
    async def handle(request):
        try:
            action = request.path_params["action"]
            require(action in actions, "not_found", 404)
            require(request.method == actions[action], "method_not_allowed", 405)
            require(not request.url.query, "query_not_allowed")
            require(len(os.getenv("YALLA_LIVE_ADMIN_TOKEN", "")) >= 32, "pilot_not_configured", 503)
            auth = request.headers.get("authorization", "")
            require(auth.startswith("Bearer ") and 32 <= len(auth[7:]) <= 256, "unauthorized", 401)
            if action == "notifications/stream":
                did, device = pilot.device(auth[7:])
                require(not device["streaming"], "stream_already_connected", 409)
                device["streaming"] = True
                return StreamingResponse(pilot.stream(did, device), media_type="text/event-stream",
                                         headers={"Cache-Control":"no-cache, no-store", "X-Accel-Buffering":"no"})
            body = await body_json(request) if request.method == "POST" else {}
            # No awaits within process: operations are atomic on the ASGI event loop.
            return response(pilot.process(action, auth[7:], body))
        except APIError as exc:
            return response({"error":exc.message}, exc.status)
