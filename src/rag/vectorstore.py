import threading

import chromadb

from src.ingestion.loader import PROJECT_ROOT

VECTORSTORE_PATH = PROJECT_ROOT / "data" / "vectorstore"

# The agent may issue several search calls in one turn, which LangGraph runs
# in parallel threads. Constructing PersistentClient concurrently for the same
# path races inside chromadb (KeyError on its shared-system registry), so the
# process keeps exactly one client, created under a lock.
_lock = threading.Lock()
_client: chromadb.ClientAPI | None = None


def get_client() -> chromadb.ClientAPI:
    global _client
    with _lock:
        if _client is None:
            VECTORSTORE_PATH.mkdir(parents=True, exist_ok=True)
            # Embedded use only. Never run Chroma's HTTP server (`chroma run`)
            # for this project: its server mode has unpatched advisories
            # (e.g. CVE-2026-45829, pre-auth code execution).
            _client = chromadb.PersistentClient(
                path=str(VECTORSTORE_PATH),
                settings=chromadb.Settings(anonymized_telemetry=False),
            )
        return _client


def get_collection(name: str):
    """Chroma's bundled local ONNX embedder (all-MiniLM-L6-v2) is used by
    default — no API key, no cost, no rate limit. Only the chatbot's
    generation step uses an LLM provider."""
    client = get_client()
    return client.get_or_create_collection(name=name)
