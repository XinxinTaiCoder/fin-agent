from pathlib import Path

import pymupdf4llm

from src.ingestion.loader import PROJECT_ROOT, get_company, get_raw_report_path


def extract_statement_markdown(company_id: str, statement: str) -> str:
    """Render a statement's verified page range to Markdown (tables preserved).

    This is a purely rule-based step (no LLM) — it just gets clean, readable
    table text out of the PDF. Mapping line items to standardized fields is
    the next (LLM-assisted) step.
    """
    company = get_company(company_id)
    pages_1_indexed = company["statement_pages"][statement]
    pdf_path = get_raw_report_path(company_id)
    # pymupdf4llm takes 0-indexed page numbers
    pages_0_indexed = [p - 1 for p in pages_1_indexed]
    return pymupdf4llm.to_markdown(str(pdf_path), pages=pages_0_indexed)


def extract_all_statements(company_id: str) -> dict[str, str]:
    company = get_company(company_id)
    return {
        statement: extract_statement_markdown(company_id, statement)
        for statement in company["statement_pages"]
    }


def write_interim_markdown(company_id: str) -> list[Path]:
    company = get_company(company_id)
    out_dir = PROJECT_ROOT / "data" / "interim" / company_id
    out_dir.mkdir(parents=True, exist_ok=True)

    written = []
    for statement, markdown in extract_all_statements(company_id).items():
        out_path = out_dir / f"{statement}.md"
        out_path.write_text(markdown, encoding="utf-8")
        written.append(out_path)
    return written


if __name__ == "__main__":
    for company_id in ("tesla", "xiaomi", "byd"):
        paths = write_interim_markdown(company_id)
        print(f"{company_id}: wrote {len(paths)} files -> {[str(p) for p in paths]}")
