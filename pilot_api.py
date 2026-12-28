"""Transport adapter for explicitly consented pilot activities.

Tokens are accepted only as HTTP Authorization headers, never MCP arguments,
URLs or request bodies. Journey payloads are returned to the caller only.
"""
import asyncio
import inspect
import json
import os
import re
import time
import uuid

from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse
import pilot_feedback as store
from provider_capture import suppress_capture

HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
SESSION_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
MAX_BODY = 8192

def bearer(headers):
    value = headers.get("authorization", "")
    if not value.startswith("Bearer ") or not 32 <= len(value[7:]) <= 128:
        raise PermissionError("Unauthorized")
    return value[7:]

def session_credentials(session_id, token):
    try:
        if not isinstance(session_id, str):
            raise ValueError()
        uuid.UUID(session_id)
    except (ValueError, AttributeError, TypeError):
        raise PermissionError("Unauthorized") from None
    if not isinstance(token, str) or not SESSION_TOKEN.fullmatch(token):
        raise PermissionError("Unauthorized")

def enabled():
    if os.getenv("PILOT_ENABLED") != "1":
        raise PermissionError("Pilot is not enabled")

def checked_fields(data, required, optional=()):
    if not required <= set(data) or set(data) - required - set(optional):
        raise ValueError("Invalid fields")

async def run_operation(operations, session_id, token, operation, arguments):
    enabled()
    session_credentials(session_id, token)
    if not isinstance(operation, str) or operation not in operations or not isinstance(arguments, dict):
        raise ValueError("Unsupported pilot operation")
    fn = operations[operation]
    # Only documented arguments are admitted; reject unknown/missing fields before reserving.
    inspect.signature(fn).bind(**arguments)
    if len(json.dumps(arguments, ensure_ascii=False).encode()) > 4096:
        raise ValueError("Arguments too large")
    event_id = await asyncio.to_thread(store.reserve_operation, session_id, token, operation)
    started = time.monotonic()
    suppression = suppress_capture.set(True)
    try:
        try:
            if inspect.iscoroutinefunction(fn):
                result = await fn(**arguments)
            else:
                result = await asyncio.to_thread(fn, **arguments)
        except Exception:
            await asyncio.to_thread(store.finish_operation, session_id, token, event_id, operation,
                                    round((time.monotonic()-started)*1000), {}, True)
            return {"status": "provider_error", "event_id": event_id}
        await asyncio.to_thread(store.finish_operation, session_id, token, event_id, operation,
                                round((time.monotonic()-started)*1000), result)
        return {"status": "completed", "event_id": event_id, "result": result}
    finally:
        suppress_capture.reset(suppression)

async def submit(session_id, token, rating, category, outcome="unknown", comment=None, approved=False, event_id=None):
    enabled()
    session_credentials(session_id, token)
    return await asyncio.to_thread(store.submit, session_id, token, rating, category, outcome, comment, approved, event_id)

async def handle(request, operations):
    def response(data, status=200):
        return JSONResponse(data, status_code=status, headers=HEADERS)
    try:
        token = bearer(request.headers)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_BODY:
                return response({"error":"request_too_large"}, 413)
            raw.extend(chunk)
        data = json.loads(raw or b"{}")
        if not isinstance(data, dict):
            raise ValueError()
        action = request.path_params["action"]
        if action == "start":
            enabled()
            checked_fields(data, {"consent"})
            result = await asyncio.to_thread(store.start, token, data["consent"])
        elif action == "feedback":
            checked_fields(data, {"session_id","rating","category"}, {"outcome","comment","approved","event_id"})
            result = await submit(token=token, **data)
        elif action == "operation":
            checked_fields(data, {"session_id","operation","arguments"})
            result = await run_operation(operations, token=token, **data)
        elif action == "revoke":
            checked_fields(data, {"session_id"})
            session_credentials(data["session_id"], token)
            result = await asyncio.to_thread(store.revoke, data["session_id"], token)
        elif action == "export":
            checked_fields(data, set())
            result = await asyncio.to_thread(store.export, token)
        else:
            return response({"error":"not_found"}, 404)
        return response(result)
    except PermissionError:
        return response({"error":"unauthorized"}, 401)
    except (ValueError, KeyError, TypeError, AttributeError, ClientDisconnect, OverflowError):
        return response({"error":"invalid_request"}, 400)
    except Exception:
        # No exception body, SQL, secret, user input or provider error text in response/log.
        return response({"error":"storage_unavailable"}, 503)
