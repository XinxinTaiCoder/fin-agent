from src.ingestion.loader import get_company
from src.metrics.fx import to_usd
from src.metrics.schema import load_canonical_schema

# Statements state a unit multiplier (e.g. "in millions") that applies to
# monetary line items, but explicitly NOT to per-share figures (e.g. Tesla's
# header: "in millions, except per share data") — and share counts aren't
# money at all, so they should never go through FX conversion.
PER_SHARE_FIELDS = {"eps_basic", "eps_diluted"}
SHARE_COUNT_FIELDS = {"weighted_avg_shares_basic", "weighted_avg_shares_diluted"}


def _balance_sheet_fields() -> set[str]:
    return set(load_canonical_schema()["balance_sheet"].keys())


def normalize_to_usd(
    company_id: str, facts_by_year: dict[int, dict[str, float]]
) -> dict[int, dict[str, float]]:
    """Convert raw per-statement units (thousands/millions, native currency)
    into plain USD, so absolute figures are comparable across companies.

    Ratios computed by formulas.compute_ratios() don't need this — they
    divide same-company same-unit figures, so currency/unit cancel out.
    This matters only when comparing absolute amounts (e.g. "whose revenue
    is bigger") across companies reporting in different currencies/units.
    """
    company = get_company(company_id)
    currency = company["currency"]
    unit_multiplier = company.get("unit_multiplier", 1)
    bs_fields = _balance_sheet_fields()

    normalized: dict[int, dict[str, float]] = {}
    for year, fields in facts_by_year.items():
        normalized[year] = {}
        for field, value in fields.items():
            if field in SHARE_COUNT_FIELDS:
                # A count of shares, scaled like money but never FX-converted.
                normalized[year][field] = value * unit_multiplier
                continue
            if field in PER_SHARE_FIELDS:
                # Already a per-share amount — no unit multiplier; FX-convert
                # using the average rate (EPS is a full-year flow metric).
                usd_value = to_usd(value, currency, year, "flow")
                if usd_value is not None:
                    normalized[year][field] = usd_value
                continue

            base_value = value * unit_multiplier
            basis = "point_in_time" if field in bs_fields else "flow"
            usd_value = to_usd(base_value, currency, year, basis)
            if usd_value is not None:
                normalized[year][field] = usd_value
    return normalized


if __name__ == "__main__":
    import json
    import sys

    from src.metrics.aggregate import load_company_facts_by_fiscal_year

    company_id = sys.argv[1] if len(sys.argv) > 1 else "tesla"
    facts = load_company_facts_by_fiscal_year(company_id)
    print(json.dumps(normalize_to_usd(company_id, facts), indent=2))
