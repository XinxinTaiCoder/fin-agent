import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

from src.extraction.llm_structurer import structure_statement
from src.ingestion.loader import PROJECT_ROOT, load_companies, report_sources

load_dotenv(PROJECT_ROOT / ".env")


def _jobs(only: list[tuple[str, str]] | None):
    """(company_id, statement, suffix) for every statement of every filing.
    `only` pairs match either "income_statement" (all filings) or one filing,
    e.g. "income_statement.ar2024"."""
    for company_id in load_companies():
        for suffix, report in report_sources(company_id):
            for statement in report["statement_pages"]:
                if only and not {(company_id, statement), (company_id, f"{statement}{suffix}")} & set(only):
                    continue
                yield company_id, statement, suffix


def main(provider: str = "glm", only: list[tuple[str, str]] | None = None) -> None:
    for company_id, statement, suffix in _jobs(only):
        out_path = PROJECT_ROOT / "data" / "interim" / company_id / f"{statement}{suffix}_structured.json"
        print(f"[{company_id}/{statement}{suffix}] structuring via {provider}...", flush=True)
        start = time.time()
        try:
            result = structure_statement(company_id, statement, provider, suffix)
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"  FAILED after {time.time() - start:.1f}s: {exc}", flush=True)
            continue
        out_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        canonical = [i.label_standard for i in result.line_items if i.is_canonical]
        if duplicates := sorted({f for f in canonical if canonical.count(f) > 1}):
            # aggregate keeps only the last value per field, so a duplicate
            # silently overwrites another line — check the output by hand.
            print(f"  WARNING: canonical field used more than once: {duplicates}", flush=True)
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
