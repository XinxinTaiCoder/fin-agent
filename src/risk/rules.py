from typing import Optional

import yaml
from pydantic import BaseModel

from src.ingestion.loader import PROJECT_ROOT
from src.metrics.formulas import compute_ratios

RISK_RULES_PATH = PROJECT_ROOT / "configs" / "risk_rules.yaml"


class RiskSignal(BaseModel):
    code: str
    severity: str
    description: str
    fiscal_year: int
    evidence: dict[str, Optional[float]]


def load_risk_rules() -> dict:
    with open(RISK_RULES_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _yoy_change(curr: Optional[float], prev: Optional[float]) -> Optional[float]:
    if curr is None or prev is None or prev == 0:
        return None
    return (curr - prev) / abs(prev)


def evaluate_rules(facts_by_year: dict[int, dict[str, float]]) -> list[RiskSignal]:
    """Evaluate deterministic risk rules against each fiscal year's facts,
    plus year-over-year rules across consecutive years present in the input.

    This is the rule-based half of risk detection — no LLM involved, so it
    runs on whatever data has already been extracted/aggregated, regardless
    of LLM provider availability. The semantic half (scanning MD&A / risk
    factor language for red flags) is a separate, LLM-assisted step.
    """
    rules = load_risk_rules()
    years = sorted(facts_by_year)
    ratios_by_year = {year: compute_ratios(facts_by_year[year]) for year in years}
    signals: list[RiskSignal] = []

    for year in years:
        ratios = ratios_by_year[year]

        cfg = rules["low_current_ratio"]
        current_ratio = ratios.get("current_ratio")
        if current_ratio is not None and current_ratio < cfg["threshold"]:
            signals.append(
                RiskSignal(
                    code="low_current_ratio",
                    severity=cfg["severity"],
                    description=cfg["description"],
                    fiscal_year=year,
                    evidence={"current_ratio": current_ratio},
                )
            )

        cfg = rules["low_quick_ratio"]
        quick_ratio = ratios.get("quick_ratio")
        if quick_ratio is not None and quick_ratio < cfg["threshold"]:
            signals.append(
                RiskSignal(
                    code="low_quick_ratio",
                    severity=cfg["severity"],
                    description=cfg["description"],
                    fiscal_year=year,
                    evidence={"quick_ratio": quick_ratio},
                )
            )

        cfg = rules["high_debt_to_assets"]
        debt_to_assets = ratios.get("debt_to_assets")
        if debt_to_assets is not None and debt_to_assets > cfg["threshold"]:
            signals.append(
                RiskSignal(
                    code="high_debt_to_assets",
                    severity=cfg["severity"],
                    description=cfg["description"],
                    fiscal_year=year,
                    evidence={"debt_to_assets": debt_to_assets},
                )
            )

        cfg = rules["weak_cfo_to_net_income"]
        cfo_to_ni = ratios.get("cfo_to_net_income")
        if cfo_to_ni is not None and cfo_to_ni < cfg["threshold"]:
            signals.append(
                RiskSignal(
                    code="weak_cfo_to_net_income",
                    severity=cfg["severity"],
                    description=cfg["description"],
                    fiscal_year=year,
                    evidence={"cfo_to_net_income": cfo_to_ni},
                )
            )

        cfg = rules["negative_free_cash_flow"]
        fcf = ratios.get("free_cash_flow")
        if fcf is not None and fcf < 0:
            signals.append(
                RiskSignal(
                    code="negative_free_cash_flow",
                    severity=cfg["severity"],
                    description=cfg["description"],
                    fiscal_year=year,
                    evidence={"free_cash_flow": fcf},
                )
            )

    for prev_year, curr_year in zip(years, years[1:]):
        prev_facts, curr_facts = facts_by_year[prev_year], facts_by_year[curr_year]
        prev_ratios, curr_ratios = ratios_by_year[prev_year], ratios_by_year[curr_year]

        cfg = rules["revenue_decline_yoy"]
        revenue_growth = _yoy_change(curr_facts.get("revenue"), prev_facts.get("revenue"))
        if revenue_growth is not None and revenue_growth < cfg["threshold"]:
            signals.append(
                RiskSignal(
                    code="revenue_decline_yoy",
                    severity=cfg["severity"],
                    description=cfg["description"],
                    fiscal_year=curr_year,
                    evidence={"revenue_yoy_growth": revenue_growth},
                )
            )

        cfg = rules["net_income_decline_yoy"]
        ni_curr = curr_facts.get("net_income_attributable_to_parent") or curr_facts.get(
            "net_income"
        )
        ni_prev = prev_facts.get("net_income_attributable_to_parent") or prev_facts.get(
            "net_income"
        )
        ni_growth = _yoy_change(ni_curr, ni_prev)
        if ni_growth is not None and ni_growth < cfg["threshold"]:
            signals.append(
                RiskSignal(
                    code="net_income_decline_yoy",
                    severity=cfg["severity"],
                    description=cfg["description"],
                    fiscal_year=curr_year,
                    evidence={"net_income_yoy_growth": ni_growth},
                )
            )

        cfg = rules["gross_margin_drop_yoy"]
        gm_curr, gm_prev = curr_ratios.get("gross_margin"), prev_ratios.get("gross_margin")
        if gm_curr is not None and gm_prev is not None:
            delta = gm_curr - gm_prev
            if delta < cfg["threshold"]:
                signals.append(
                    RiskSignal(
                        code="gross_margin_drop_yoy",
                        severity=cfg["severity"],
                        description=cfg["description"],
                        fiscal_year=curr_year,
                        evidence={"gross_margin_delta": delta, "prior": gm_prev, "current": gm_curr},
                    )
                )

    return signals


if __name__ == "__main__":
    import sys

    from src.metrics.aggregate import load_company_facts_by_fiscal_year

    company_id = sys.argv[1] if len(sys.argv) > 1 else "tesla"
    facts = load_company_facts_by_fiscal_year(company_id)
    for signal in evaluate_rules(facts):
        print(f"[{signal.severity.upper()}] FY{signal.fiscal_year} {signal.code}: {signal.description} {signal.evidence}")
