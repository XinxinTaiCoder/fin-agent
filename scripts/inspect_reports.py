import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf

from src.extraction.pdf_utils import find_statement_pages
from src.ingestion.loader import get_raw_report_path, load_companies


def main() -> None:
    for company_id in load_companies():
        path = get_raw_report_path(company_id)
        with pymupdf.open(path) as doc:
            page_count = doc.page_count

        hits = find_statement_pages(path)

        print(f"\n=== {company_id} ({path.name}) ===")
        print(f"total pages: {page_count}")
        for statement, pages in hits.items():
            shown = pages[:5] if pages else "NOT FOUND"
            print(f"  {statement}: {shown}")


if __name__ == "__main__":
    main()
