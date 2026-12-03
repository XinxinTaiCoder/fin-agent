import chromadb

from src.ingestion.loader import PROJECT_ROOT

VECTORSTORE_PATH = PROJECT_ROOT / "data" / "vectorstore"


def get_client() -> chromadb.ClientAPI:
    VECTORSTORE_PATH.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(VECTORSTORE_PATH))


def get_collection(name: str):
    """Chroma's bundled local ONNX embedder (all-MiniLM-L6-v2) is used by
    default — no API key, no cost, no rate limit. Only the chatbot's
    generation step uses an LLM provider."""
    client = get_client()
    return client.get_or_create_collection(name=name)
