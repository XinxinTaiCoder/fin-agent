from typing import Optional


def safe_div(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def compute_ratios(facts: dict[str, float]) -> dict[str, Optional[float]]:
    """Compute standard financial ratios from one fiscal year's canonical facts.

    `facts` is a flat {canonical_field: value} dict, e.g. from
    aggregate.load_company_facts_by_fiscal_year(company_id)[fiscal_year].
    Missing inputs yield None for the dependent ratios rather than raising,
    since not every company reports every canonical field.
    """
    # Prefer the figure attributable to parent-company shareholders (the
    # conventional basis for margins/ROE/EPS) over the fully consolidated
    # figure that also includes non-controlling interests' share.
    revenue = facts.get("revenue")
    cost_of_revenue = facts.get("cost_of_revenue")
    gross_profit = facts.get("gross_profit")
    if gross_profit is None and revenue is not None and cost_of_revenue is not None:
        # Some presentations (e.g. CAS multi-step format) don't report an
        # explicit gross profit subtotal line at all.
        gross_profit = revenue - cost_of_revenue
    operating_income = facts.get("operating_income")
    net_income = facts.get("net_income_attributable_to_parent") or facts.get("net_income")
    rd_expense = facts.get("rd_expense")

    total_assets = facts.get("total_assets")
    total_equity = facts.get("total_equity_attributable_to_parent") or facts.get("total_equity")
    total_liabilities = facts.get("total_liabilities")
    current_assets = facts.get("total_current_assets")
    current_liabilities = facts.get("total_current_liabilities")
    inventories = facts.get("inventories")

    cfo = facts.get("cfo")
    capex = facts.get("capex")

    quick_assets = None
    if current_assets is not None and inventories is not None:
        quick_assets = current_assets - inventories

    free_cash_flow = None
    if cfo is not None and capex is not None:
        free_cash_flow = cfo - abs(capex)

    return {
        "gross_margin": safe_div(gross_profit, revenue),
        "operating_margin": safe_div(operating_income, revenue),
        "net_margin": safe_div(net_income, revenue),
        "rd_intensity": safe_div(rd_expense, revenue),
        "roe": safe_div(net_income, total_equity),
        "roa": safe_div(net_income, total_assets),
        "debt_to_assets": safe_div(total_liabilities, total_assets),
        "current_ratio": safe_div(current_assets, current_liabilities),
        "quick_ratio": safe_div(quick_assets, current_liabilities),
        # Earnings-quality ratio: meaningless for a loss (a negative CFO over
        # a negative profit would read as a healthy positive ratio).
        "cfo_to_net_income": safe_div(cfo, net_income) if net_income is not None and net_income > 0 else None,
        "free_cash_flow": free_cash_flow,
    }
