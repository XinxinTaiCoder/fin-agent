import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

from src.extraction.llm_structurer import structure_statement
from src.ingestion.loader import PROJECT_ROOT, load_companies

load_dotenv(PROJECT_ROOT / ".env")


def main(provider: str = "glm", only: list[tuple[str, str]] | None = None) -> None:
    companies = load_companies()
    for company_id, company in companies.items():
        out_dir = PROJECT_ROOT / "data" / "interim" / company_id
        for statement in company["statement_pages"]:
            if only and (company_id, statement) not in only:
                continue
            out_path = out_dir / f"{statement}_structured.json"
            print(f"[{company_id}/{statement}] structuring via {provider}...", flush=True)
            start = time.time()
            try:
                result = structure_statement(company_id, statement, provider)
            except Exception as exc:  # noqa: BLE001 - report and continue
                print(f"  FAILED after {time.time() - start:.1f}s: {exc}", flush=True)
                continue
            out_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
            print(
                f"  OK: {len(result.periods)} periods, {len(result.line_items)} line items "
                f"in {time.time() - start:.1f}s -> {out_path}",
                flush=True,
            )


if __name__ == "__main__":
    provider = sys.argv[1] if len(sys.argv) > 1 else "glm"
    pairs = None
    if len(sys.argv) > 2:
        pairs = [tuple(pair.split(":")) for pair in sys.argv[2].split(",")]
    main(provider, pairs)
