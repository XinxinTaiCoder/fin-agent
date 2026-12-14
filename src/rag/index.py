"""Vector search over a small, file-based index.

Documents are embedded once with Gemini's embedding model and the vectors are
committed under data/index/, so the server needs no vector database and no
local embedding model: a search is one embedding call for the query plus a
NumPy dot product over a few hundred vectors.
"""

import hashlib
import json
import os
import threading
import time
from functools import lru_cache

import numpy as np
from google import genai
from google.genai import errors
from google.genai import types

from src.ingestion.loader import PROJECT_ROOT

INDEX_DIR = PROJECT_ROOT / "data" / "index"
EMBEDDING_MODEL = "gemini-embedding-001"
DIMENSIONS = 768
BATCH_SIZE = 50

_lock = threading.Lock()


@lru_cache(maxsize=1)
def _client() -> genai.Client:
    return genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        # Fail fast instead of hanging on a stalled connection.
        http_options=types.HttpOptions(timeout=20_000),
    )


def _embed_batch(texts: list[str], task_type: str):
    return _client().models.embed_content(
        model=EMBEDDING_MODEL,
        contents=texts,
        config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=DIMENSIONS),
    )


def _embed(texts: list[str], task_type: str, wait_on_quota: bool = False) -> np.ndarray:
    """`wait_on_quota` is for offline index builds only: the free tier counts
    each text as one request (100/minute), so a build sleeps out 429s. Live
    queries fail fast instead of holding a request open."""
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start : start + BATCH_SIZE]
        for attempt in range(8):
            try:
                response = _embed_batch(batch, task_type)
                break
            except errors.ClientError as e:
                if not (wait_on_quota and e.code == 429) or attempt == 7:
                    raise
                print(f"  embedding quota hit, waiting 65s ({start}/{len(texts)} done)", flush=True)
                time.sleep(65)
        vectors.extend(e.values for e in response.embeddings)
    matrix = np.asarray(vectors, dtype=np.float32)
    # Truncated (768-d) Gemini embeddings aren't unit length; normalise so a
    # dot product is cosine similarity.
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


def _digest(text: str) -> str:
    return hashlib.sha256(f"{EMBEDDING_MODEL}:{DIMENSIONS}:{text}".encode()).hexdigest()


def build_index(name: str, docs: list[dict]) -> tuple[int, int]:
    """Write the index for `docs` ({"id", "text", "metadata"}), re-embedding
    only texts that changed since the last build. Returns (total, embedded)."""
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    previous: dict[str, np.ndarray] = {}
    try:
        old_docs, old_vectors = _read(name)
        previous = {_digest(d["text"]): v for d, v in zip(old_docs, old_vectors)}
    except FileNotFoundError:
        pass

    missing = [d["text"] for d in docs if _digest(d["text"]) not in previous]
    if missing:
        previous.update(zip(map(_digest, missing), _embed(missing, "RETRIEVAL_DOCUMENT", wait_on_quota=True)))
    vectors = np.stack([previous[_digest(d["text"])] for d in docs]) if docs else np.zeros((0, DIMENSIONS))

    with _lock:
        np.save(INDEX_DIR / f"{name}.npy", vectors.astype(np.float32))
        (INDEX_DIR / f"{name}.json").write_text(
            json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        _load.cache_clear()
    return len(docs), len(missing)


def _read(name: str) -> tuple[list[dict], np.ndarray]:
    docs = json.loads((INDEX_DIR / f"{name}.json").read_text(encoding="utf-8"))
    vectors = np.load(INDEX_DIR / f"{name}.npy")
    if len(docs) != len(vectors):
        raise ValueError(f"index {name} is inconsistent: {len(docs)} docs, {len(vectors)} vectors")
    return docs, vectors


@lru_cache(maxsize=8)
def _load(name: str) -> tuple[list[dict], np.ndarray]:
    return _read(name)


@lru_cache(maxsize=256)
def _query_vector(query: str) -> np.ndarray:
    return _embed([query], "RETRIEVAL_QUERY")[0]


def search(name: str, query: str, n_results: int = 5, where: dict | None = None) -> list[dict]:
    """Top matches as {"text", "metadata", "score"}; `where` filters on exact
    metadata values."""
    with _lock:
        docs, vectors = _load(name)
    keep = [i for i, d in enumerate(docs) if all(d["metadata"].get(k) == v for k, v in (where or {}).items())]
    if not keep:
        return []
    scores = vectors[keep] @ _query_vector(query)
    best = np.argsort(-scores)[:n_results]
    return [
        {"text": docs[keep[i]]["text"], "metadata": docs[keep[i]]["metadata"], "score": float(scores[i])}
        for i in best
    ]
