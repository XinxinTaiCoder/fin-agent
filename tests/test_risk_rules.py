import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.risk.rules import evaluate_rules


def test_detects_liquidity_and_leverage_signals():
    facts = {
        2025: {
            "revenue": 100.0,
            "net_income": 10.0,
            "total_current_assets": 20.0,
            "total_current_liabilities": 30.0,  # current_ratio 0.67 -> low
            "inventories": 5.0,
            "total_assets": 200.0,
            "total_liabilities": 160.0,  # debt_to_assets 0.8 -> high
            "cfo": 2.0,  # cfo_to_net_income 0.2 -> weak
            "capex": -5.0,  # free_cash_flow -3 -> negative
        }
    }
    codes = {s.code for s in evaluate_rules(facts)}
    assert "low_current_ratio" in codes
    assert "low_quick_ratio" in codes
    assert "high_debt_to_assets" in codes
    assert "weak_cfo_to_net_income" in codes
    assert "negative_free_cash_flow" in codes


def test_detects_yoy_declines():
    facts = {
        2024: {"revenue": 100.0, "net_income": 20.0, "gross_profit": 40.0},
        2025: {"revenue": 90.0, "net_income": 10.0, "gross_profit": 27.0},
    }
    signals = evaluate_rules(facts)
    by_code = {s.code: s for s in signals}

    assert "revenue_decline_yoy" in by_code
    assert by_code["revenue_decline_yoy"].fiscal_year == 2025

    assert "net_income_decline_yoy" in by_code
    assert by_code["net_income_decline_yoy"].evidence["net_income_yoy_growth"] == -0.5

    assert "gross_margin_drop_yoy" in by_code


def test_healthy_company_triggers_no_signals():
    facts = {
        2024: {
            "revenue": 100.0,
            "net_income": 15.0,
            "gross_profit": 40.0,
            "total_current_assets": 50.0,
            "total_current_liabilities": 20.0,
            "inventories": 5.0,
            "total_assets": 200.0,
            "total_liabilities": 60.0,
            "cfo": 20.0,
            "capex": -5.0,
        },
        2025: {
            "revenue": 110.0,
            "net_income": 18.0,
            "gross_profit": 45.0,
            "total_current_assets": 55.0,
            "total_current_liabilities": 20.0,
            "inventories": 5.0,
            "total_assets": 220.0,
            "total_liabilities": 60.0,
            "cfo": 22.0,
            "capex": -5.0,
        },
    }
    assert evaluate_rules(facts) == []


if __name__ == "__main__":
    test_detects_liquidity_and_leverage_signals()
    test_detects_yoy_declines()
    test_healthy_company_triggers_no_signals()
    print("all tests passed")
