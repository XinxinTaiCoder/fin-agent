import pymupdf

from src.ingestion.loader import PROJECT_ROOT, get_company, get_raw_report_path, load_companies


def extract_narrative_text(company_id: str, section: str) -> str:
    """Plain text (not table-aware Markdown) for a narrative section's page
    range — prose doesn't need table structure preserved."""
    company = get_company(company_id)
    start, end = company["narrative_sections"][section]
    pdf_path = get_raw_report_path(company_id)

    with pymupdf.open(pdf_path) as doc:
        pages_text = [doc[p - 1].get_text() for p in range(start, end + 1)]
    return "\n\n".join(pages_text)


def write_interim_narrative(company_id: str) -> list:
    company = get_company(company_id)
    out_dir = PROJECT_ROOT / "data" / "interim" / company_id
    out_dir.mkdir(parents=True, exist_ok=True)

    written = []
    for section in company.get("narrative_sections", {}):
        text = extract_narrative_text(company_id, section)
        out_path = out_dir / f"{section}.txt"
        out_path.write_text(text, encoding="utf-8")
        written.append(out_path)
    return written


if __name__ == "__main__":
    import sys

    for company_id in sys.argv[1:] or load_companies():
        paths = write_interim_narrative(company_id)
        print(f"{company_id}: wrote {len(paths)} files -> {[str(p) for p in paths]}")
