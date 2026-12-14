import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.metrics import aggregate
from src.metrics.schema import LineItem, Period, StructuredStatement


def test_expense_fields_forced_positive(monkeypatch):
    # Simulates a filer whose table presents R&D as a negative/subtracted
    # number (as Xiaomi's did) vs. one that presents it as plain positive
    # (as Tesla's did) — both should end up positive after aggregation.
    def fake_load_statement(company_id, statement, suffix=""):
        period = Period(
            key="P1", label_in_source="2025", fiscal_year=2025,
            period_type="annual", period_basis="discrete", period_months=12,
        )
        if statement == "income_statement":
            items = [
                LineItem(label_original="R&D", label_standard="rd_expense",
                         is_canonical=True, values={"P1": -50.0}),
                LineItem(label_original="Revenue", label_standard="revenue",
                         is_canonical=True, values={"P1": 1000.0}),
            ]
        else:
            items = []
        return StructuredStatement(
            company_id=company_id, statement=statement, periods=[period], line_items=items
        )

    monkeypatch.setattr(aggregate, "load_statement", fake_load_statement)
    monkeypatch.setattr(aggregate, "report_sources", lambda company_id: [("", {})])
    facts = aggregate.load_company_facts_by_fiscal_year("fake_co")
    assert facts[2025]["rd_expense"] == 50.0
    assert facts[2025]["revenue"] == 1000.0


def test_supplementary_filing_only_fills_missing_years(monkeypatch):
    # Primary (FY2025 report) covers 2025+2024; the older FY2024 report
    # covers 2024+2023 with a different (pre-restatement) 2024 revenue.
    filings = {"": {2025: 300.0, 2024: 200.0}, ".ar2024": {2024: 199.0, 2023: 100.0}}

    def fake_load_statement(company_id, statement, suffix=""):
        years = filings[suffix] if statement == "income_statement" else {}
        periods = [
            Period(key=f"P{y}", label_in_source=str(y), fiscal_year=y,
                   period_type="annual", period_basis="discrete", period_months=12)
            for y in years
        ]
        items = [LineItem(label_original="Revenue", label_standard="revenue", is_canonical=True,
                          values={f"P{y}": v for y, v in years.items()})] if years else []
        return StructuredStatement(company_id=company_id, statement=statement, periods=periods, line_items=items)

    monkeypatch.setattr(aggregate, "load_statement", fake_load_statement)
    monkeypatch.setattr(aggregate, "report_sources", lambda company_id: [("", {}), (".ar2024", {})])
    facts = aggregate.load_company_facts_by_fiscal_year("fake_co")
    assert {y: f["revenue"] for y, f in facts.items()} == {2025: 300.0, 2024: 200.0, 2023: 100.0}


if __name__ == "__main__":
    class _FakeMonkeypatch:
        def setattr(self, obj, name, value):
            setattr(obj, name, value)

    test_expense_fields_forced_positive(_FakeMonkeypatch())
    test_supplementary_filing_only_fills_missing_years(_FakeMonkeypatch())
    print("all tests passed")
