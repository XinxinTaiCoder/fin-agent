"""Comparable, display-ready metrics per company — the single source of truth
shared by the API/dashboard and the chatbot's comparison tools."""

from typing import Optional

from src.ingestion.loader import get_company, load_companies
from src.metrics.aggregate import load_company_facts_by_fiscal_year
from src.metrics.formulas import compute_ratios
from src.metrics.normalize import normalize_to_usd

# key -> (中文名, unit). "usd" amounts are FX-converted; the rest are unitless.
METRICS: dict[str, tuple[str, str]] = {
    "revenue": ("营业收入", "usd"),
    "net_income": ("归母净利润", "usd"),
    "cfo": ("经营活动现金流", "usd"),
    "free_cash_flow": ("自由现金流", "usd"),
    "rd_expense": ("研发费用", "usd"),
    "total_assets": ("总资产", "usd"),
    "revenue_growth": ("营收同比", "percent"),
    "net_income_growth": ("净利润同比", "percent"),
    "gross_margin": ("毛利率", "percent"),
    "operating_margin": ("营业利润率", "percent"),
    "net_margin": ("净利率", "percent"),
    "rd_intensity": ("研发费用率", "percent"),
    "roe": ("ROE（期末权益）", "percent"),
    "roa": ("ROA（期末资产）", "percent"),
    "debt_to_assets": ("资产负债率", "percent"),
    "current_ratio": ("流动比率", "multiple"),
    "quick_ratio": ("速动比率", "multiple"),
    "cfo_to_net_income": ("经营现金流/净利润", "multiple"),
}


def _net_income(facts: dict[str, float]) -> Optional[float]:
    parent = facts.get("net_income_attributable_to_parent")
    return parent if parent is not None else facts.get("net_income")


def _growth(curr: Optional[float], prev: Optional[float]) -> Optional[float]:
    if curr is None or prev is None or prev == 0:
        return None
    return (curr - prev) / abs(prev)


def company_metrics(company_id: str) -> dict[int, dict[str, Optional[float]]]:
    """{fiscal_year: {metric: value or None}} with every METRICS key present."""
    native = load_company_facts_by_fiscal_year(company_id)
    usd = normalize_to_usd(company_id, native)

    result: dict[int, dict[str, Optional[float]]] = {}
    for year in sorted(native):
        facts, prev = native[year], native.get(year - 1, {})
        usd_facts = usd.get(year, {})
        values = {
            **compute_ratios(facts),
            "revenue": usd_facts.get("revenue"),
            "net_income": _net_income(usd_facts),
            "cfo": usd_facts.get("cfo"),
            "rd_expense": usd_facts.get("rd_expense"),
            "total_assets": usd_facts.get("total_assets"),
            # Overrides the native-unit figure from compute_ratios above.
            "free_cash_flow": compute_ratios(usd_facts)["free_cash_flow"],
            # Growth uses reported currency, so FX moves don't distort it.
            "revenue_growth": _growth(facts.get("revenue"), prev.get("revenue")),
            "net_income_growth": _growth(_net_income(facts), _net_income(prev)),
        }
        result[year] = {key: values.get(key) for key in METRICS}
    return result


def company_profile(company_id: str) -> dict:
    company = get_company(company_id)
    fields = ("name_zh", "name_en", "ticker", "standard", "currency", "fiscal_year", "report_type")
    return {"id": company_id, **{f: company[f] for f in fields}}


def comparison() -> dict:
    return {
        "metrics": [{"key": k, "label": label, "unit": u} for k, (label, u) in METRICS.items()],
        "companies": [
            {**company_profile(cid), "years": company_metrics(cid)} for cid in load_companies()
        ],
    }
