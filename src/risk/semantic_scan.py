import json
import re
import time
from functools import lru_cache

import opencc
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

Write "key_audit_matters", "notable_disclosures" and "summary" in Simplified \
Chinese (简体中文) — even when the report is in Traditional Chinese — keeping well-known English terms in parentheses where \
helpful, e.g. "汽车质保准备金（Automotive Warranty Reserve）".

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
- "description": one-sentence plain-language description of the risk, \
  written in Simplified Chinese (简体中文) — even when the source is in \
  Traditional Chinese, never write 繁體字 in the description. Write any amount exactly as the \
  source states it, with the source's own unit (e.g. "人民币110,699,472千元", \
  "$8.18 billion") — do NOT convert units or round to 亿/万
- "evidence_quote": a short (<40 word) quote copied EXACTLY from the text, \
  in its original language, supporting this signal. Copy one contiguous \
  passage character for character; do not translate, paraphrase or join \
  separate passages with "..."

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
    # Whether evidence_quote was found in the source text. Models sometimes
    # paraphrase or invent "quotes"; unverified ones are flagged in the UI.
    quote_verified: bool = False
    # Whether every number in the description also appears in the source.
    numbers_verified: bool = False


@lru_cache(maxsize=1)
def _t2s() -> opencc.OpenCC:
    return opencc.OpenCC("t2s")


def to_simplified(text: str) -> str:
    """The prompt asks for Simplified Chinese, but with a Traditional Chinese
    source (BYD's HK filing) the model still slips into 繁體字. Convert
    deterministically. Never apply this to evidence quotes, which must stay
    verbatim."""
    return _t2s().convert(text)


def simplify_opinion(opinion: "AuditorOpinionReview") -> None:
    opinion.summary = to_simplified(opinion.summary)
    opinion.key_audit_matters = [to_simplified(m) for m in opinion.key_audit_matters]
    opinion.notable_disclosures = [to_simplified(d) for d in opinion.notable_disclosures]


def _squash(text: str) -> str:
    # PDF extraction breaks lines and spaces differently from how a model
    # copies text, so compare with all whitespace removed.
    return re.sub(r"\s+", "", text).replace("’", "'").replace("“", '"').replace("”", '"')


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in_source(description: str, source: str) -> bool:
    """Catch the model altering figures it restates (e.g. 14,925,006 -> 14,925,000)."""
    digits_only = re.sub(r"[\s,]", "", source)
    for number in _NUMBER.findall(description):
        if number.replace(",", "").rstrip(".") not in digits_only:
            return False
    return True


def quote_in_source(quote: str, source: str) -> bool:
    haystack = _squash(source)
    parts = [_squash(p) for p in re.split(r"\.\.\.|…", quote)]
    parts = [p for p in parts if p]
    return bool(parts) and all(p in haystack for p in parts)


def _load_narrative_text(company_id: str, section: str) -> str:
    path = PROJECT_ROOT / "data" / "interim" / company_id / f"{section}.txt"
    return path.read_text(encoding="utf-8")


def _invoke(provider: str, prompt: str) -> str:
    # The extraction client has retries disabled (it runs its own loop), so
    # retry transient connection/overload errors here.
    llm = get_llm(provider)
    for attempt in range(3):
        try:
            return llm.invoke(prompt).content
        except Exception:
            if attempt == 2:
                raise
            time.sleep(10 * (attempt + 1))


def scan_auditor_report(company_id: str, provider: str = "gemini") -> AuditorOpinionReview:
    text = _load_narrative_text(company_id, "auditor_report")
    parsed = _parse_json_object(_invoke(provider, AUDITOR_REPORT_PROMPT.format(text=text)))
    opinion = AuditorOpinionReview(company_id=company_id, **parsed)
    simplify_opinion(opinion)
    return opinion


def scan_risk_narrative(
    company_id: str, section: str, provider: str = "gemini"
) -> list[RiskNarrativeSignal]:
    text = _load_narrative_text(company_id, section)
    content = _invoke(provider, RISK_NARRATIVE_PROMPT.format(section_label=section, text=text)).strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.startswith("json"):
            content = content[4:]
    items = json.loads(content)
    signals = [RiskNarrativeSignal(**item) for item in items]
    for signal in signals:
        signal.description = to_simplified(signal.description)
        signal.quote_verified = quote_in_source(signal.evidence_quote, text)
        signal.numbers_verified = numbers_in_source(signal.description, text)
    return signals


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
