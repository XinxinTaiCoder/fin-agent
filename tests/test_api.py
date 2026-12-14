import json
import threading
import time
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api import main
from src.api.security import ChatGuard
from src.ingestion.loader import load_companies

client = TestClient(main.app)


def _events(response) -> list[dict]:
    return [json.loads(l[6:]) for l in response.text.splitlines() if l.startswith("data: ")]


def _ask(content="hi"):
    return client.post("/api/chat", json={"messages": [{"role": "user", "content": content}]})


def test_data_endpoints():
    assert len(client.get("/api/comparison").json()["companies"]) == len(load_companies())
    assert all(r["report"] for r in client.get("/api/risks").json())


def setup_function():
    main.guard = ChatGuard()


def test_chat_streams_events_then_done():
    with patch.object(main, "stream_chat", return_value=iter([{"type": "token", "text": "好"}])):
        assert _events(_ask()) == [{"type": "token", "text": "好"}, {"type": "done"}]


def test_chat_reports_rate_limit_without_leaking_details():
    def boom(_):
        raise RuntimeError("429 RESOURCE_EXHAUSTED secret-detail")
        yield

    with patch.object(main, "stream_chat", boom):
        (event,) = _events(_ask())
    assert event["type"] == "error" and "额度" in event["message"]
    assert "secret-detail" not in event["message"]


def test_chat_retries_once_when_gemini_is_overloaded():
    attempts = []

    def flaky(_):
        attempts.append(1)
        yield {"type": "token", "text": "半截" if len(attempts) == 1 else "完整"}
        if len(attempts) == 1:
            raise RuntimeError("503 UNAVAILABLE. high demand")

    with patch.object(main, "stream_chat", flaky), patch.object(main, "RETRY_DELAY_SECONDS", 0):
        types = [e["type"] for e in _events(_ask())]
    assert types == ["token", "reset", "token", "done"]


def test_stalled_model_call_times_out_and_frees_the_slot():
    release = threading.Event()

    def stall(_):
        yield {"type": "token", "text": "开始"}
        release.wait(5)  # stands in for a network call that never returns

    with patch.object(main, "stream_chat", stall), patch.object(main, "ANSWER_DEADLINE_SECONDS", 0.5):
        started = time.monotonic()
        events = _events(_ask())
        elapsed = time.monotonic() - started
    release.set()
    assert events[0] == {"type": "token", "text": "开始"}
    assert events[-1] == {"type": "error", "message": "回答超时，请稍后重试。"}
    assert elapsed < 3
    # The concurrency slot was released despite the stuck call.
    for _ in range(3):
        assert main.guard.concurrency.acquire(blocking=False)


def test_chat_rejects_bad_input():
    assert _ask("").status_code == 422
    assert client.post("/api/chat", json={"messages": []}).status_code == 422
    bad = {"messages": [{"role": "system", "content": "x"}]}
    assert client.post("/api/chat", json=bad).status_code == 422


if __name__ == "__main__":
    setup_function()
    test_data_endpoints()
    setup_function()
    test_chat_streams_events_then_done()
    setup_function()
    test_chat_reports_rate_limit_without_leaking_details()
    setup_function()
    test_chat_retries_once_when_gemini_is_overloaded()
    setup_function()
    test_stalled_model_call_times_out_and_frees_the_slot()
    setup_function()
    test_chat_rejects_bad_input()
    print("all tests passed")
