from pydantic import BaseModel

from src.ingestion.loader import get_company
from src.metrics.aggregate import load_company_facts_by_fiscal_year
from src.risk.rules import RiskSignal, evaluate_rules
from src.risk.semantic_scan import (
    AuditorOpinionReview,
    RiskNarrativeSignal,
    scan_auditor_report,
    scan_risk_narrative,
)


class CompanyRiskReport(BaseModel):
    company_id: str
    quantitative_signals: list[RiskSignal]
    auditor_opinion: AuditorOpinionReview
    narrative_signals: dict[str, list[RiskNarrativeSignal]]


def build_risk_report(company_id: str, provider: str = "gemini") -> CompanyRiskReport:
    facts = load_company_facts_by_fiscal_year(company_id)
    quantitative_signals = evaluate_rules(facts)

    auditor_opinion = scan_auditor_report(company_id, provider)

    company = get_company(company_id)
    narrative_signals = {}
    for section in company.get("narrative_sections", {}):
        if section == "auditor_report":
            continue
        narrative_signals[section] = scan_risk_narrative(company_id, section, provider)

    return CompanyRiskReport(
        company_id=company_id,
        quantitative_signals=quantitative_signals,
        auditor_opinion=auditor_opinion,
        narrative_signals=narrative_signals,
    )


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv

    from src.ingestion.loader import PROJECT_ROOT

    load_dotenv(PROJECT_ROOT / ".env")

    company_id = sys.argv[1] if len(sys.argv) > 1 else "tesla"
    report = build_risk_report(company_id)

    out_path = PROJECT_ROOT / "data" / "interim" / company_id / "risk_report.json"
    out_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    print(f"wrote {out_path}")
