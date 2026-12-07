"""FastAPI backend. Run with `python -m src.api` (see __main__.py for why)."""

import json
import logging
import queue
import threading
import time
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints, model_validator

from src.api.security import BodySizeLimitMiddleware, ChatGuard, client_key, too_many_requests

from src.chatbot.agent import stream_chat
from src.ingestion.loader import PROJECT_ROOT, get_company, load_companies
from src.metrics.overview import company_profile, comparison
from src.risk.report import CompanyRiskReport

load_dotenv(PROJECT_ROOT / ".env")
logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 2
# Hard cap on one answer, retries included. The Gemini client's timeout only
# bounds the gap between stream chunks, and a stalled connection was seen to
# hang for 15+ minutes while holding a concurrency slot.
ANSWER_DEADLINE_SECONDS = 90
# Model calls that outlive the deadline can't be interrupted, only abandoned;
# cap how many such threads may be alive so stalls can't pile up.
MAX_MODEL_THREADS = 8
_model_threads = threading.BoundedSemaphore(MAX_MODEL_THREADS)


class AnswerTimeout(Exception):
    pass


def _stream_with_deadline(messages: list[dict], deadline: float):
    """Yield stream_chat events, raising AnswerTimeout at the deadline even if
    the model call is blocked inside the network client."""
    if not _model_threads.acquire(blocking=False):
        raise AnswerTimeout("too many stalled model calls")
    events: queue.Queue = queue.Queue()
    abandoned = threading.Event()
    finished = object()

    def produce():
        try:
            for event in stream_chat(messages):
                if abandoned.is_set():
                    return
                events.put(event)
            events.put(finished)
        except Exception as exc:
            events.put(exc)
        finally:
            _model_threads.release()

    threading.Thread(target=produce, daemon=True).start()
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AnswerTimeout("answer deadline exceeded")
            try:
                item = events.get(timeout=remaining)
            except queue.Empty:
                raise AnswerTimeout("answer deadline exceeded") from None
            if item is finished:
                return
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        abandoned.set()

# 20 messages of up to 8000 characters would allow ~480 KB of Chinese text,
# far more than a conversation needs; cap the whole history instead.
MAX_TOTAL_CHARS = 24_000
MAX_BODY_BYTES = 128 * 1024

# No interactive docs or schema in production: nothing here is for third parties.
app = FastAPI(title="Fin-Agent API", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(BodySizeLimitMiddleware, max_bytes=MAX_BODY_BYTES)
guard = ChatGuard()


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(min_length=1, max_length=8000)]


class ChatRequest(BaseModel):
    # The client holds the conversation; the server keeps no session state.
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def _limit_total_size(self) -> "ChatRequest":
        if sum(len(m.content) for m in self.messages) > MAX_TOTAL_CHARS:
            raise ValueError(f"conversation exceeds {MAX_TOTAL_CHARS} characters")
        if self.messages[-1].role != "user":
            raise ValueError("last message must be from the user")
        return self


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/comparison")
def get_comparison() -> dict:
    return comparison()


@app.get("/api/risks")
def get_risks() -> list[dict]:
    reports = []
    for company_id in load_companies():
        path = PROJECT_ROOT / "data" / "interim" / company_id / "risk_report.json"
        report = None
        if path.exists():
            report = CompanyRiskReport.model_validate_json(path.read_text(encoding="utf-8"))
        reports.append(
            {
                "company": company_profile(company_id),
                "report": report,
                # 1-indexed PDF page ranges, so the UI can say where a signal came from.
                "sections": get_company(company_id).get("narrative_sections", {}),
            }
        )
    return reports


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def _chat_events(messages: list[dict]):
    # The slot is taken inside the generator so it is always released: the
    # generator's cleanup runs on completion, error or client disconnect.
    if not guard.concurrency.acquire(blocking=False):
        yield _sse({"type": "error", "message": "当前请求较多，请稍后再试。"})
        return
    try:
        yield from _answer(messages)
    finally:
        guard.concurrency.release()


def _answer(messages: list[dict]):
    deadline = time.monotonic() + ANSWER_DEADLINE_SECONDS
    for attempt in range(MAX_ATTEMPTS):
        try:
            for event in _stream_with_deadline(messages, deadline):
                yield _sse(event)
            yield _sse({"type": "done"})
            return
        except AnswerTimeout:
            logger.warning("chat answer timed out (attempt %d)", attempt + 1)
            yield _sse({"type": "error", "message": "回答超时，请稍后重试。"})
            return
        except Exception as exc:
            # Headers are already sent, so failures must travel in the stream.
            logger.exception("chat failed (attempt %d)", attempt + 1)
            error = str(exc)
            overloaded = "503 UNAVAILABLE" in error
            if overloaded and attempt + 1 < MAX_ATTEMPTS and time.monotonic() + RETRY_DELAY_SECONDS < deadline:
                # Gemini can drop out mid-answer; tell the client to discard
                # the partial text before the answer is generated again.
                yield _sse({"type": "reset"})
                time.sleep(RETRY_DELAY_SECONDS)
                continue
            if "429" in error or "RESOURCE_EXHAUSTED" in error:
                message = "Gemini 免费额度暂时用完了，请稍等一分钟再试。"
            elif overloaded:
                message = "Gemini 当前负载过高，请稍后再试。"
            else:
                message = "回答生成失败，请重试。详细原因见后端日志。"
            yield _sse({"type": "error", "message": message})
            return


@app.post("/api/chat", response_model=None)
def chat(body: ChatRequest, request: Request) -> StreamingResponse:
    # Validation (and the body size limit) run first, so malformed requests
    # are refused without spending anyone's quota.
    if refusal := guard.check(client_key(request)):
        return too_many_requests(*refusal)
    return StreamingResponse(
        _chat_events([m.model_dump() for m in body.messages]),
        media_type="text/event-stream",
        # no-transform stops the Next.js proxy from gzip-buffering the stream.
        headers={"Cache-Control": "no-cache, no-transform"},
    )
