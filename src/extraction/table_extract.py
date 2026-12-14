from pathlib import Path

import pymupdf4llm

from src.ingestion.loader import PROJECT_ROOT, get_raw_report_path, load_companies, report_sources


def extract_statement_markdown(company_id: str, statement: str, report: dict) -> str:
    """Render a statement's verified page range to Markdown (tables preserved).

    This is a purely rule-based step (no LLM) — it just gets clean, readable
    table text out of the PDF. Mapping line items to standardized fields is
    the next (LLM-assisted) step.
    """
    pdf_path = get_raw_report_path(company_id, report)
    # pymupdf4llm takes 0-indexed page numbers
    pages_0_indexed = [p - 1 for p in report["statement_pages"][statement]]
    return pymupdf4llm.to_markdown(str(pdf_path), pages=pages_0_indexed)


def write_interim_markdown(company_id: str) -> list[Path]:
    """`{statement}.md` for the primary filing, `{statement}.<id>.md` for
    each supplementary one."""
    out_dir = PROJECT_ROOT / "data" / "interim" / company_id
    out_dir.mkdir(parents=True, exist_ok=True)

    written = []
    for suffix, report in report_sources(company_id):
        for statement in report["statement_pages"]:
            out_path = out_dir / f"{statement}{suffix}.md"
            out_path.write_text(extract_statement_markdown(company_id, statement, report), encoding="utf-8")
            written.append(out_path)
    return written


if __name__ == "__main__":
    import sys

    for company_id in sys.argv[1:] or load_companies():
        paths = write_interim_markdown(company_id)
        print(f"{company_id}: wrote {len(paths)} files -> {[str(p) for p in paths]}")
