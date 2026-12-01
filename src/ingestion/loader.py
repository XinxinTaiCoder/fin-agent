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


def get_raw_report_path(company_id: str) -> Path:
    company = get_company(company_id)
    path = PROJECT_ROOT / company["raw_path"]
    if not path.exists():
        raise FileNotFoundError(
            f"Report for '{company_id}' not found at {path}. "
            "Ingestion from live data sources (SEC EDGAR / cninfo / HKEXnews) "
            "is not yet implemented — place the filing under data/raw/ manually."
        )
    return path
