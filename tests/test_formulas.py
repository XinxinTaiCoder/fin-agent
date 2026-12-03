import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.metrics.formulas import compute_ratios, safe_div


def test_safe_div_handles_missing_and_zero():
    assert safe_div(10, 2) == 5
    assert safe_div(None, 2) is None
    assert safe_div(10, None) is None
    assert safe_div(10, 0) is None


def test_compute_ratios_basic():
    facts = {
        "revenue": 100.0,
        "gross_profit": 40.0,
        "operating_income": 20.0,
        "net_income": 10.0,
        "rd_expense": 5.0,
        "total_assets": 200.0,
        "total_equity": 80.0,
        "total_liabilities": 120.0,
        "total_current_assets": 60.0,
        "total_current_liabilities": 30.0,
        "inventories": 10.0,
        "cfo": 15.0,
        "capex": -8.0,
    }
    ratios = compute_ratios(facts)

    assert ratios["gross_margin"] == 0.4
    assert ratios["operating_margin"] == 0.2
    assert ratios["net_margin"] == 0.1
    assert ratios["rd_intensity"] == 0.05
    assert ratios["roe"] == 0.125
    assert ratios["roa"] == 0.05
    assert ratios["debt_to_assets"] == 0.6
    assert ratios["current_ratio"] == 2.0
    assert ratios["quick_ratio"] == (60.0 - 10.0) / 30.0
    assert ratios["cfo_to_net_income"] == 1.5
    assert ratios["free_cash_flow"] == 15.0 - 8.0


def test_compute_ratios_missing_fields_return_none():
    ratios = compute_ratios({"revenue": 100.0})
    assert ratios["gross_margin"] is None
    assert ratios["roe"] is None
    assert ratios["free_cash_flow"] is None


def test_compute_ratios_derives_gross_profit_when_absent():
    # CAS-style multi-step income statements often have no explicit "gross
    # profit" line — derive it from revenue - cost_of_revenue instead.
    ratios = compute_ratios({"revenue": 100.0, "cost_of_revenue": 70.0})
    assert ratios["gross_margin"] == 0.3


if __name__ == "__main__":
    test_safe_div_handles_missing_and_zero()
    test_compute_ratios_basic()
    test_compute_ratios_missing_fields_return_none()
    test_compute_ratios_derives_gross_profit_when_absent()
    print("all tests passed")
