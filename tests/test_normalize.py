import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.metrics.fx import to_usd
from src.metrics.normalize import normalize_to_usd


def test_to_usd_passthrough_for_usd():
    assert to_usd(100.0, "USD", 2025, "flow") == 100.0


def test_to_usd_uses_average_rate_for_flow():
    # 2025 CNY average rate is 7.1878 (configs/fx_rates.yaml)
    result = to_usd(718.78, "CNY", 2025, "flow")
    assert abs(result - 100.0) < 0.01


def test_to_usd_uses_period_end_rate_for_balance_sheet():
    # 2025 CNY period-end rate is 7.0010
    result = to_usd(700.10, "CNY", 2025, "point_in_time")
    assert abs(result - 100.0) < 0.01


def test_to_usd_missing_year_returns_none():
    assert to_usd(100.0, "CNY", 1999, "flow") is None


def test_normalize_to_usd_byd_like_company(monkeypatch):
    # BYD-like: currency CNY, unit_multiplier 1000 (RMB'000), one flow field
    # (revenue) and one balance-sheet field (total_assets), plus EPS/shares.
    from src.ingestion import loader

    def fake_get_company(company_id):
        return {"currency": "CNY", "unit_multiplier": 1000}

    monkeypatch.setattr(loader, "get_company", fake_get_company)
    import src.metrics.normalize as normalize_module

    monkeypatch.setattr(normalize_module, "get_company", fake_get_company)

    facts = {
        2025: {
            "revenue": 803964958.0,  # RMB'000 -> RMB 803,964,958,000
            "total_assets": 100000.0,  # RMB'000 -> RMB 100,000,000
            "eps_basic": 3.58,  # already RMB per share, not thousands
            "weighted_avg_shares_basic": 9117.0,  # thousands of shares
        }
    }
    normalized = normalize_to_usd("byd", facts)

    expected_revenue_usd = (803964958.0 * 1000) / 7.1878  # average rate (flow)
    expected_assets_usd = (100000.0 * 1000) / 7.0010  # period-end rate (balance sheet)
    expected_eps_usd = 3.58 / 7.1878  # no unit multiplier on per-share
    expected_shares = 9117.0 * 1000  # scaled, not FX-converted

    assert abs(normalized[2025]["revenue"] - expected_revenue_usd) < 1
    assert abs(normalized[2025]["total_assets"] - expected_assets_usd) < 1
    assert abs(normalized[2025]["eps_basic"] - expected_eps_usd) < 0.001
    assert normalized[2025]["weighted_avg_shares_basic"] == expected_shares


if __name__ == "__main__":
    test_to_usd_passthrough_for_usd()
    test_to_usd_uses_average_rate_for_flow()
    test_to_usd_uses_period_end_rate_for_balance_sheet()
    test_to_usd_missing_year_returns_none()

    class _FakeMonkeypatch:
        def setattr(self, obj, name, value):
            setattr(obj, name, value)

    test_normalize_to_usd_byd_like_company(_FakeMonkeypatch())
    print("all tests passed")
