from concurrent.futures import ThreadPoolExecutor

from src.agent.tools import get_metrics
from src.metrics.overview import METRICS, company_metrics, comparison
from src.rag import index


def test_every_metric_key_present_for_every_company():
    for company in comparison()["companies"]:
        for values in company["years"].values():
            assert set(values) == set(METRICS)


def test_free_cash_flow_is_in_usd_not_native_units():
    # BYD reports in RMB'000; USD FCF must be cfo - capex after conversion.
    fcf = company_metrics("byd")[2025]["free_cash_flow"]
    assert -14e9 < fcf < -13e9


def test_undisclosed_metric_stays_none():
    assert company_metrics("xiaomi")[2025]["current_ratio"] is None


def test_get_metrics_covers_all_companies_and_rejects_unknown():
    text = get_metrics.invoke({})
    assert all(name in text for name in ("特斯拉", "小米", "比亚迪"))
    assert "未知公司" in get_metrics.invoke({"company_id": "nio"})


def test_committed_index_loads_consistently_under_concurrent_use():
    index._load.cache_clear()
    with ThreadPoolExecutor(8) as pool:
        loaded = list(pool.map(lambda _: index._load("financial_reports"), range(8)))
    docs, vectors = loaded[0]
    assert len(docs) == len(vectors) > 0
    assert {d["metadata"]["company_id"] for d in docs} == {"tesla", "xiaomi", "byd", "meituan"}


if __name__ == "__main__":
    test_every_metric_key_present_for_every_company()
    test_free_cash_flow_is_in_usd_not_native_units()
    test_undisclosed_metric_stays_none()
    test_get_metrics_covers_all_companies_and_rejects_unknown()
    test_committed_index_loads_consistently_under_concurrent_use()
    print("all tests passed")
