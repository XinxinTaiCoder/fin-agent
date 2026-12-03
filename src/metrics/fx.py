from typing import Literal, Optional

import yaml

from src.ingestion.loader import PROJECT_ROOT

FX_RATES_PATH = PROJECT_ROOT / "configs" / "fx_rates.yaml"

Basis = Literal["point_in_time", "flow"]


def load_fx_rates() -> dict:
    with open(FX_RATES_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)["rates"]


def to_usd(value: float, currency: str, fiscal_year: int, basis: Basis) -> Optional[float]:
    """Convert a value already in base currency units (not thousands/millions) to USD.

    Uses the period-end rate for point-in-time (balance sheet) figures and
    the full-year average rate for flow (income statement / cash flow
    statement) figures, matching how companies translate foreign-currency
    subsidiaries when consolidating.
    """
    if currency == "USD":
        return value

    rates = load_fx_rates()
    year_rates = rates.get(currency, {}).get(fiscal_year)
    if year_rates is None:
        return None

    rate_key = "period_end" if basis == "point_in_time" else "average"
    rate = year_rates[rate_key]
    return value / rate
