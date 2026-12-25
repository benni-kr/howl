"""Small single-process safeguards for HOWL's JSON API."""

import os
import time
from collections import OrderedDict, deque

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

DEFAULT_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"


def allowed_origins() -> list[str]:
    origins = [
        v.strip().rstrip("/")
        for v in os.environ.get("HOWL_ORIGINS", DEFAULT_ORIGINS).split(",")
        if v.strip()
    ]
    if any("*" in origin or not origin.startswith(("http://", "https://")) for origin in origins):
        raise ValueError("Configure HOWL_ORIGINS with explicit web origins")
    return origins


class RequestPolicy:
    def __init__(self, app: ASGIApp):
        self.app = app
        self.windows: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()

    def permitted(self, client: str, bucket: str, limit: int) -> bool:
        # Keep costs bounded even if an installation receives many client addresses.
        key = (client, bucket)
        now = time.monotonic()
        window = self.windows.setdefault(key, deque())
        self.windows.move_to_end(key)
        if len(self.windows) > 4096:
            self.windows.popitem(last=False)
        while window and now - window[0] >= 60:
            window.popleft()
        if len(window) >= limit:
            return False
        window.append(now)
        return True

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH", "DELETE"):
            await self.app(scope, receive, send)
            return
        path = scope["path"].rstrip("/")
        client = (scope.get("client") or ("unknown", 0))[0]
        if path.startswith("/api/auth/"):
            bucket, limit, size = "auth", 30, 4096
        elif path.startswith("/api/issues"):
            bucket, limit, size = "issues", 15, 16384
        elif path == "/api/check_shapes":
            bucket, limit, size = "shapes", 360, 2**21
        else:
            bucket, limit, size = "writes", 60, 2**21
        if not self.permitted(client, bucket, limit):
            await JSONResponse(
                {"detail": "Too many requests. Retry in a minute."},
                429,
                headers={"Retry-After": "60"},
            )(scope, receive, send)
            return

        oversized = JSONResponse({"detail": "Request too large"}, 413)
        length = Headers(scope=scope).get("content-length")
        if length and (not length.isdecimal() or len(length) > 10 or int(length) > size):
            await oversized(scope, receive, send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > size:
                await oversized(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body"):
                break
        pending = True

        async def replay() -> Message:
            nonlocal pending
            if pending:
                pending = False
                return {"type": "http.request", "body": bytes(body)}
            return await receive()

        await self.app(scope, replay, send)
