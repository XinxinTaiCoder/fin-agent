"""Re-run the deterministic post-processing on existing risk reports
(Simplified Chinese conversion, quote and number checks against the source
text) without calling an LLM: python -m src.risk.verify [company_id ...]"""

import sys

from src.ingestion.loader import PROJECT_ROOT, load_companies
from src.risk.report import CompanyRiskReport
from src.risk.semantic_scan import (
    numbers_in_source,
    quote_in_source,
    simplify_opinion,
    to_simplified,
)


def verify_report(company_id: str) -> tuple[int, int]:
    path = PROJECT_ROOT / "data" / "interim" / company_id / "risk_report.json"
    report = CompanyRiskReport.model_validate_json(path.read_text(encoding="utf-8"))
    simplify_opinion(report.auditor_opinion)
    checked = verified = 0
    for section, signals in report.narrative_signals.items():
        source = (PROJECT_ROOT / "data" / "interim" / company_id / f"{section}.txt").read_text(encoding="utf-8")
        for signal in signals:
            signal.description = to_simplified(signal.description)
            signal.quote_verified = quote_in_source(signal.evidence_quote, source)
            signal.numbers_verified = numbers_in_source(signal.description, source)
            checked += 1
            verified += signal.quote_verified and signal.numbers_verified
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return verified, checked


if __name__ == "__main__":
    for company_id in sys.argv[1:] or list(load_companies()):
        verified, checked = verify_report(company_id)
        print(f"{company_id}: {verified}/{checked} signals fully verified")
