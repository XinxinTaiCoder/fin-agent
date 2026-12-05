"""Abuse protection for the API: rate limits, a concurrency cap and a request
body size limit. State is in memory, so it covers one backend process and
resets on restart (good enough for a single-instance demo deployment)."""

import ipaddress
import os
import threading
import time
from collections import defaultdict, deque

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


def _env_int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


class SlidingWindowLimiter:
    """Allows at most `limit` hits per key within any `window` seconds."""

    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, now: float | None = None) -> float | None:
        """Record a hit; return None if allowed, else seconds until a retry can succeed."""
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return hits[0] + self.window - now
            hits.append(now)
            # Forget idle keys so rotating IPs can't grow memory without bound.
            if len(self._hits) > 10_000:
                for stale in [k for k, v in self._hits.items() if not v or v[-1] <= now - self.window]:
                    del self._hits[stale]
            return None


class ChatGuard:
    """Every limit a chat request must pass. Per-client limits stop one visitor
    hogging the service; global limits cap total Gemini spend even if an
    attacker rotates or spoofs IP addresses."""

    def __init__(self):
        self.per_client_minute = SlidingWindowLimiter(_env_int("CHAT_LIMIT_PER_IP_MINUTE", 3), 60)
        self.per_client_day = SlidingWindowLimiter(_env_int("CHAT_LIMIT_PER_IP_DAY", 30), 86_400)
        self.global_minute = SlidingWindowLimiter(_env_int("CHAT_LIMIT_GLOBAL_MINUTE", 6), 60)
        self.global_day = SlidingWindowLimiter(_env_int("CHAT_LIMIT_GLOBAL_DAY", 200), 86_400)
        self.concurrency = threading.BoundedSemaphore(_env_int("CHAT_MAX_CONCURRENT", 3))

    def check(self, client: str) -> tuple[str, float] | None:
        """Return (message, retry_after_seconds) when the request must be refused.

        Checked from narrowest to widest, so a client already over its own
        limit can't use up the shared budget for everyone else.
        """
        for limiter, key, message in (
            (self.per_client_minute, client, "提问太频繁，请稍后再试。"),
            (self.per_client_day, client, "今天的提问次数已用完，请明天再来。"),
            (self.global_minute, "*", "当前访问人数较多，请稍后再试。"),
            (self.global_day, "*", "今日服务额度已用完，请明天再来。"),
        ):
            if (retry_after := limiter.hit(key)) is not None:
                return message, retry_after
        return None


def client_key(request: Request) -> str:
    """Identify the client for rate limiting.

    X-Forwarded-For is client-controlled, and Next.js's rewrite proxy passes
    an incoming value through unchanged, so it's only trusted when
    TRUSTED_PROXY_HOPS says how many proxies we control append to it (e.g. 1
    behind a platform that overwrites/appends the header). With the default
    0, the socket peer is used: behind the local Next.js proxy all visitors
    then share one bucket, which fails safe rather than open.
    """
    hops = _env_int("TRUSTED_PROXY_HOPS", 0)
    address = request.client.host if request.client else "unknown"
    if hops > 0:
        forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(forwarded) >= hops:
            address = forwarded[-hops]
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address[:64]
    if ip.version == 6:
        # One IPv6 user typically controls a whole /64.
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def too_many_requests(message: str, retry_after: float) -> JSONResponse:
    return JSONResponse(
        {"detail": message},
        status_code=429,
        headers={"Retry-After": str(max(1, int(retry_after + 0.999)))},
    )


class BodySizeLimitMiddleware:
    """Reject request bodies over `max_bytes` before anything parses them,
    including chunked uploads that send no Content-Length."""

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        too_large = JSONResponse({"detail": "请求内容过大。"}, status_code=413)

        length = dict(scope["headers"]).get(b"content-length")
        if length is not None and (not length.isdigit() or int(length) > self.max_bytes):
            await too_large(scope, receive, send)
            return

        chunks, size, more = [], 0, True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_bytes:
                await too_large(scope, receive, send)
                return
            chunks.append(chunk)
            more = message.get("more_body", False)

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
