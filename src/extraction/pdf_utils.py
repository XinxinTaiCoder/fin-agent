from pathlib import Path

import pymupdf

# Keywords used to locate the three core financial statements. Reports mix English
# (Tesla 10-K, Xiaomi AR) and Chinese (BYD AR under CAS) terminology.
STATEMENT_KEYWORDS = {
    "income_statement": [
        "consolidated statements of operations",
        "consolidated income statement",
        "consolidated statement of profit or loss",
        "consolidated statement of comprehensive income",
        "合并利润表",  # simplified (A-share style)
        "合併利潤表",  # traditional (HK filings)
    ],
    "balance_sheet": [
        "consolidated balance sheet",
        "consolidated statement of financial position",
        "合并资产负债表",
        "合併資產負債表",
    ],
    "cash_flow_statement": [
        "consolidated statements of cash flows",
        "consolidated statement of cash flows",
        "合并现金流量表",
        "合併現金流量表",
    ],
}


def extract_pages_text(pdf_path: Path) -> list[str]:
    with pymupdf.open(pdf_path) as doc:
        return [page.get_text() for page in doc]


def find_statement_pages(pdf_path: Path, header_window: int = 200) -> dict[str, list[int]]:
    """Locate statement pages by matching keywords near the top of the page.

    A keyword appearing anywhere on the page (e.g. "our consolidated balance
    sheet" mentioned in MD&A prose) is a weak signal; real statement pages
    have the title as a heading near the top, so we only match within the
    first `header_window` characters.
    """
    pages = extract_pages_text(pdf_path)
    hits: dict[str, list[int]] = {key: [] for key in STATEMENT_KEYWORDS}
    for page_num, text in enumerate(pages, start=1):
        # Titles sometimes wrap across lines (e.g. "CONSOLIDATED INCOME\nSTATEMENT"),
        # so collapse whitespace before matching the header window.
        header = " ".join(text[:header_window].lower().split())
        for statement, keywords in STATEMENT_KEYWORDS.items():
            if any(kw.lower() in header for kw in keywords):
                hits[statement].append(page_num)
    return hits
