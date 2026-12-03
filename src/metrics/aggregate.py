from src.ingestion.loader import PROJECT_ROOT
from src.metrics.schema import StructuredStatement

STATEMENTS = ("income_statement", "balance_sheet", "cash_flow_statement")

# Cost/expense fields are economically always a magnitude, but source tables
# present them inconsistently — some filers show the line item as a plain
# positive number, others as "(1,234)" (which the extraction prompt is told
# to read as negative) because the table lays expenses out as a subtraction.
# Force these to a positive magnitude so downstream ratios (e.g. rd_intensity)
# don't flip sign depending on how one company's table happened to format it.
ALWAYS_POSITIVE_MAGNITUDE_FIELDS = {
    "cost_of_revenue",
    "rd_expense",
    "sga_expense",
    "selling_expense",
    "admin_expense",
    "other_operating_expense",
}


def load_statement(company_id: str, statement: str) -> StructuredStatement:
    path = PROJECT_ROOT / "data" / "interim" / company_id / f"{statement}_structured.json"
    return StructuredStatement.model_validate_json(path.read_text(encoding="utf-8"))


def load_company_facts_by_fiscal_year(company_id: str) -> dict[int, dict[str, float]]:
    """Merge canonical line items from all three statements, keyed by fiscal year.

    Assumes at most one reported value per (canonical field, fiscal year) per
    statement — true for the annual reports this project currently ingests.
    A quarterly-aware version will need to key on (fiscal_year, period_type,
    period_basis, period_months) too, since an interim filing can report both
    a discrete quarter and a YTD cumulative figure for the same fiscal year.
    """
    facts: dict[int, dict[str, float]] = {}
    for statement in STATEMENTS:
        parsed = load_statement(company_id, statement)
        period_key_to_year = {p.key: p.fiscal_year for p in parsed.periods}
        for item in parsed.line_items:
            if not item.is_canonical:
                continue
            for period_key, value in item.values.items():
                if value is None:
                    continue
                year = period_key_to_year.get(period_key)
                if year is None:
                    continue
                if item.label_standard in ALWAYS_POSITIVE_MAGNITUDE_FIELDS:
                    value = abs(value)
                facts.setdefault(year, {})[item.label_standard] = value
    return facts


if __name__ == "__main__":
    import json
    import sys

    company_id = sys.argv[1] if len(sys.argv) > 1 else "tesla"
    print(json.dumps(load_company_facts_by_fiscal_year(company_id), indent=2))
