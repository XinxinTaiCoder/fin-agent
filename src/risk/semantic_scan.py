import json
from typing import Literal, Optional

from pydantic import BaseModel

from src.extraction.llm_structurer import _parse_json_object, get_llm
from src.ingestion.loader import PROJECT_ROOT, get_company

AUDITOR_REPORT_PROMPT = """You are reviewing an auditor's report from a company's annual \
report/10-K, for a financial-risk-analysis system. Read the text below and \
return a single JSON object with:

- "opinion_type": one of "unqualified", "qualified", "adverse", "disclaimer"
- "going_concern_doubt": true if the auditor expresses material uncertainty \
  about the company's ability to continue as a going concern, else false
- "material_weakness": true if the auditor identifies a material weakness \
  in internal control over financial reporting, else false
- "key_audit_matters": array of short strings, one per Key Audit Matter the \
  auditor identifies (empty array if the report doesn't use this format)
- "notable_disclosures": array of short strings for anything unusual worth a \
  risk analyst's attention — e.g. a change in accounting principle, an \
  emphasis-of-matter paragraph, an unusual critical audit matter. Empty \
  array if nothing stands out beyond a routine unqualified opinion.
- "summary": one or two plain-language sentences summarizing the opinion

Return ONLY the JSON object, no prose, no markdown code fences.

--- AUDITOR'S REPORT TEXT ---
{text}
"""

RISK_NARRATIVE_PROMPT = """You are scanning a {section_label} section from a company's \
annual report/10-K for a financial-risk-analysis system. Extract the most \
material, company-specific risk signals — not generic boilerplate that \
could apply to almost any company in the industry.

Return a JSON array. For each signal, return an object with:
- "category": a short category label, e.g. "customer_concentration", \
  "regulatory", "competition", "key_person", "supply_chain", "litigation", \
  "cybersecurity", "liquidity", "fx_exposure", "credit_risk", etc.
- "severity": "low", "medium", or "high" — based on how material this risk \
  appears to be to the company specifically, not how scary it sounds
- "description": one-sentence plain-language description of the risk
- "evidence_quote": a short (<40 word) verbatim quote from the text \
  supporting this signal

Limit the output to the 5-10 MOST material signals — don't enumerate every \
risk factor bullet point. Return ONLY the JSON array, no prose, no markdown \
code fences.

--- SOURCE TEXT ---
{text}
"""


class AuditorOpinionReview(BaseModel):
    company_id: str
    opinion_type: Literal["unqualified", "qualified", "adverse", "disclaimer"]
    going_concern_doubt: bool
    material_weakness: bool
    key_audit_matters: list[str]
    notable_disclosures: list[str]
    summary: str


class RiskNarrativeSignal(BaseModel):
    category: str
    severity: Literal["low", "medium", "high"]
    description: str
    evidence_quote: str


def _load_narrative_text(company_id: str, section: str) -> str:
    path = PROJECT_ROOT / "data" / "interim" / company_id / f"{section}.txt"
    return path.read_text(encoding="utf-8")


def scan_auditor_report(company_id: str, provider: str = "gemini") -> AuditorOpinionReview:
    text = _load_narrative_text(company_id, "auditor_report")
    llm = get_llm(provider)
    response = llm.invoke(AUDITOR_REPORT_PROMPT.format(text=text))
    parsed = _parse_json_object(response.content)
    return AuditorOpinionReview(company_id=company_id, **parsed)


def scan_risk_narrative(
    company_id: str, section: str, provider: str = "gemini"
) -> list[RiskNarrativeSignal]:
    text = _load_narrative_text(company_id, section)
    llm = get_llm(provider)
    response = llm.invoke(RISK_NARRATIVE_PROMPT.format(section_label=section, text=text))
    content = response.content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.startswith("json"):
            content = content[4:]
    items = json.loads(content)
    return [RiskNarrativeSignal(**item) for item in items]


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")

    company_id = sys.argv[1] if len(sys.argv) > 1 else "tesla"

    opinion = scan_auditor_report(company_id)
    print("=== Auditor opinion ===")
    print(opinion.model_dump_json(indent=2))

    company = get_company(company_id)
    narrative_sections = [s for s in company.get("narrative_sections", {}) if s != "auditor_report"]
    for section in narrative_sections:
        print(f"\n=== {section} signals ===")
        for signal in scan_risk_narrative(company_id, section):
            print(f"[{signal.severity.upper()}] {signal.category}: {signal.description}")
            print(f"  evidence: \"{signal.evidence_quote}\"")
