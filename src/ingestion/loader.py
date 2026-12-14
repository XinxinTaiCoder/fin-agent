from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
COMPANIES_CONFIG = PROJECT_ROOT / "configs" / "companies.yaml"


def load_companies() -> dict:
    with open(COMPANIES_CONFIG, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_company(company_id: str) -> dict:
    companies = load_companies()
    if company_id not in companies:
        raise KeyError(f"Unknown company '{company_id}'. Known: {list(companies)}")
    return companies[company_id]


def report_sources(company_id: str) -> list[tuple[str, dict]]:
    """[(suffix, report)] for the primary filing (suffix "") followed by any
    `supplementary_reports` (suffix ".<id>"). A supplementary report is an
    older filing used only for fiscal years the primary one doesn't cover,
    e.g. FY2023 from the FY2024 annual report's comparative column."""
    company = get_company(company_id)
    sources = [("", company)]
    for report_id, report in (company.get("supplementary_reports") or {}).items():
        sources.append((f".{report_id}", report))
    return sources


def get_raw_report_path(company_id: str, report: dict | None = None) -> Path:
    company = get_company(company_id)
    path = PROJECT_ROOT / (report or company)["raw_path"]
    if not path.exists():
        raise FileNotFoundError(
            f"Report for '{company_id}' not found at {path}. "
            "Ingestion from live data sources (SEC EDGAR / cninfo / HKEXnews) "
            "is not yet implemented — place the filing under data/raw/ manually."
        )
    return path
