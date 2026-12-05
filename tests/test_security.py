import asyncio
import json
import os
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.requests import Request

from src.api import main
from src.api.security import BodySizeLimitMiddleware, ChatGuard, SlidingWindowLimiter, client_key

client = TestClient(main.app)
OK_STREAM = lambda _: iter([{"type": "token", "text": "ok"}])  # noqa: E731


def _fresh_guard():
    main.guard = ChatGuard()


def _ask(headers=None):
    body = {"messages": [{"role": "user", "content": "hi"}]}
    with patch.object(main, "stream_chat", OK_STREAM):
        return client.post("/api/chat", json=body, headers=headers or {})


def _request(peer: str, forwarded: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


def test_sliding_window_allows_limit_then_reports_retry_after():
    limiter = SlidingWindowLimiter(2, 60)
    assert limiter.hit("a", now=0) is None
    assert limiter.hit("a", now=1) is None
    assert limiter.hit("a", now=2) == 58
    assert limiter.hit("b", now=2) is None  # keys are independent
    assert limiter.hit("a", now=60.5) is None  # oldest hit has expired


def test_per_client_limit_returns_429_with_retry_after():
    _fresh_guard()
    assert [_ask().status_code for _ in range(3)] == [200, 200, 200]
    refused = _ask()
    assert refused.status_code == 429
    assert int(refused.headers["retry-after"]) > 0
    assert "频繁" in refused.json()["detail"]


def test_spoofed_forwarded_for_does_not_bypass_limits():
    _fresh_guard()
    statuses = [_ask({"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(5)]
    assert statuses == [200, 200, 200, 429, 429]


def test_global_limit_caps_spend_even_with_rotating_trusted_ips():
    with patch.dict(os.environ, {"TRUSTED_PROXY_HOPS": "1"}):
        _fresh_guard()
        statuses = [_ask({"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(8)]
    assert statuses == [200] * 6 + [429, 429]


def test_invalid_requests_do_not_use_quota():
    _fresh_guard()
    for _ in range(10):
        assert client.post("/api/chat", json={"messages": []}).status_code == 422
    assert _ask().status_code == 200


def test_client_key_trusts_only_configured_proxy_hops():
    assert client_key(_request("127.0.0.1", "6.6.6.6")) == "127.0.0.1"
    with patch.dict(os.environ, {"TRUSTED_PROXY_HOPS": "1"}):
        # The client can prepend anything; only the entry our proxy appended counts.
        assert client_key(_request("127.0.0.1", "6.6.6.6, 203.0.113.9")) == "203.0.113.9"
        assert client_key(_request("127.0.0.1", "2001:db8:1:2:3::9")) == "2001:db8:1:2::/64"


def test_oversized_body_rejected_before_parsing():
    huge = {"messages": [{"role": "user", "content": "x" * 200_000}]}
    assert client.post("/api/chat", json=huge).status_code == 413


def test_chunked_body_without_content_length_is_still_limited():
    async def app(scope, receive, send):
        raise AssertionError("oversized body must not reach the app")

    chunks = [{"type": "http.request", "body": b"x" * 600, "more_body": True}] * 3
    sent = []

    async def receive():
        return chunks.pop(0)

    async def send(message):
        sent.append(message)

    middleware = BodySizeLimitMiddleware(app, max_bytes=1000)
    asyncio.run(middleware({"type": "http", "headers": []}, receive, send))
    assert sent[0]["status"] == 413


def test_total_conversation_size_is_capped():
    _fresh_guard()
    messages = [
        {"role": r, "content": "长" * 7000} for r in ("user", "assistant", "user", "assistant", "user")
    ]
    assert client.post("/api/chat", json={"messages": messages}).status_code == 422


def test_concurrency_slot_released_after_errors_and_when_full():
    _fresh_guard()

    def boom(_):
        raise RuntimeError("unexpected")
        yield

    with patch.object(main, "stream_chat", boom):
        client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    # All slots are free again after a failure...
    for _ in range(3):
        assert main.guard.concurrency.acquire(blocking=False)
    # ...and with every slot busy, a request is turned away without calling the model.
    with patch.object(main, "stream_chat", side_effect=AssertionError("must not run")):
        response = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    events = [json.loads(l[6:]) for l in response.text.splitlines() if l.startswith("data: ")]
    assert events == [{"type": "error", "message": "当前请求较多，请稍后再试。"}]


def test_cross_site_form_post_is_rejected():
    # A form on another site can POST text/plain without a CORS preflight.
    body = json.dumps({"messages": [{"role": "user", "content": "hi"}]})
    response = client.post("/api/chat", content=body, headers={"Content-Type": "text/plain"})
    assert response.status_code == 422


def test_api_docs_are_not_exposed():
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("all tests passed")
