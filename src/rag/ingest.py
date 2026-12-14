import json

from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.ingestion.loader import PROJECT_ROOT, get_company, load_companies
from src.metrics.aggregate import load_company_facts_by_fiscal_year
from src.metrics.schema import StructuredStatement
from src.rag.index import build_index

FINANCIAL_COLLECTION = "financial_reports"
STANDARDS_COLLECTION = "accounting_standards"

SPLITTER = RecursiveCharacterTextSplitter(chunk_size=1200, chunk_overlap=150)


def _facts_documents(company_id: str, company: dict) -> list[dict]:
    """One readable summary chunk per fiscal year, so the chatbot can answer
    "what was X's revenue in FY2025" without needing to parse raw JSON."""
    docs = []
    facts_by_year = load_company_facts_by_fiscal_year(company_id)
    for year, facts in facts_by_year.items():
        lines = [f"{company['name_zh']} ({company['name_en']}), FY{year} 财务数据摘要："]
        for field, value in sorted(facts.items()):
            lines.append(f"  {field}: {value}")
        docs.append(
            {
                "id": f"{company_id}_facts_{year}",
                "text": "\n".join(lines),
                "metadata": {
                    "company_id": company_id,
                    "doc_type": "facts_summary",
                    "fiscal_year": year,
                    "currency": company["currency"],
                },
            }
        )
    return docs


def _line_item_documents(company_id: str, company: dict) -> list[dict]:
    """One chunk per canonical line item across all periods — lets the
    chatbot cite the original label and exact source statement."""
    docs = []
    for statement in ("income_statement", "balance_sheet", "cash_flow_statement"):
        path = PROJECT_ROOT / "data" / "interim" / company_id / f"{statement}_structured.json"
        if not path.exists():
            continue
        parsed = StructuredStatement.model_validate_json(path.read_text(encoding="utf-8"))
        period_by_key = {p.key: p for p in parsed.periods}
        for i, item in enumerate(parsed.line_items):
            if not item.is_canonical:
                continue
            value_strs = []
            for period_key, value in item.values.items():
                period = period_by_key.get(period_key)
                year = period.fiscal_year if period else "?"
                value_strs.append(f"FY{year}: {value}")
            text = (
                f"{company['name_zh']} ({company['name_en']}) {statement} — "
                f"{item.label_standard} (原文: \"{item.label_original}\"): "
                + ", ".join(value_strs)
            )
            docs.append(
                {
                    "id": f"{company_id}_{statement}_item_{i}",
                    "text": text,
                    "metadata": {
                        "company_id": company_id,
                        "doc_type": "line_item",
                        "statement": statement,
                        "label_standard": item.label_standard,
                    },
                }
            )
    return docs


def _narrative_documents(company_id: str, company: dict) -> list[dict]:
    docs = []
    for section, (start, end) in company.get("narrative_sections", {}).items():
        path = PROJECT_ROOT / "data" / "interim" / company_id / f"{section}.txt"
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for i, chunk in enumerate(SPLITTER.split_text(text)):
            docs.append(
                {
                    "id": f"{company_id}_{section}_chunk_{i}",
                    "text": chunk,
                    "metadata": {
                        "company_id": company_id,
                        "doc_type": "narrative",
                        "section": section,
                        "page_start": start,
                        "page_end": end,
                    },
                }
            )
    return docs


def _risk_report_documents(company_id: str, company: dict) -> list[dict]:
    path = PROJECT_ROOT / "data" / "interim" / company_id / "risk_report.json"
    if not path.exists():
        return []
    report = json.loads(path.read_text(encoding="utf-8"))
    docs = []

    opinion = report["auditor_opinion"]
    text = (
        f"{company['name_zh']} 审计意见: {opinion['opinion_type']}. "
        f"持续经营存疑: {opinion['going_concern_doubt']}. "
        f"内控重大缺陷: {opinion['material_weakness']}. "
        f"关键审计事项: {', '.join(opinion['key_audit_matters']) or '无'}. "
        f"值得关注的披露: {', '.join(opinion['notable_disclosures']) or '无'}. "
        f"摘要: {opinion['summary']}"
    )
    docs.append(
        {
            "id": f"{company_id}_auditor_opinion",
            "text": text,
            "metadata": {"company_id": company_id, "doc_type": "risk_auditor_opinion"},
        }
    )

    for signal in report["quantitative_signals"]:
        text = (
            f"{company['name_zh']} FY{signal['fiscal_year']} 量化风险信号 "
            f"[{signal['severity']}] {signal['code']}: {signal['description']} "
            f"证据: {signal['evidence']}"
        )
        docs.append(
            {
                "id": f"{company_id}_qsignal_{signal['fiscal_year']}_{signal['code']}",
                "text": text,
                "metadata": {
                    "company_id": company_id,
                    "doc_type": "risk_quantitative",
                    "fiscal_year": signal["fiscal_year"],
                    "severity": signal["severity"],
                },
            }
        )

    for section, signals in report["narrative_signals"].items():
        for i, signal in enumerate(signals):
            text = (
                f"{company['name_zh']} {section} 语义风险信号 "
                f"[{signal['severity']}] {signal['category']}: {signal['description']} "
                f"原文依据: \"{signal['evidence_quote']}\""
                + ("" if signal.get("quote_verified") else "（引文未在原文中逐字核实）")
                + ("" if signal.get("numbers_verified") else "（描述中有数字未在原文中找到，以原文为准）")
            )
            docs.append(
                {
                    "id": f"{company_id}_nsignal_{section}_{i}",
                    "text": text,
                    "metadata": {
                        "company_id": company_id,
                        "doc_type": "risk_narrative",
                        "section": section,
                        "severity": signal["severity"],
                    },
                }
            )
    return docs


def company_documents(company_id: str) -> list[dict]:
    company = get_company(company_id)
    return (
        _facts_documents(company_id, company)
        + _line_item_documents(company_id, company)
        + _narrative_documents(company_id, company)
        + _risk_report_documents(company_id, company)
    )


def standards_documents() -> list[dict]:
    docs = []
    for md_path in sorted((PROJECT_ROOT / "docs" / "standards").glob("*.md")):
        text = md_path.read_text(encoding="utf-8")
        for i, chunk in enumerate(SPLITTER.split_text(text)):
            docs.append(
                {
                    "id": f"{md_path.stem}_chunk_{i}",
                    "text": chunk,
                    "metadata": {"doc_type": "standards", "source_file": md_path.name},
                }
            )
    return docs


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    # Each index is rebuilt whole from current data, so a regenerated report
    # with fewer signals leaves no stale chunks; unchanged texts reuse their
    # stored vectors and cost no embedding calls.
    financial = []
    for company_id in load_companies():
        docs = company_documents(company_id)
        print(f"{company_id}: {len(docs)} financial-report chunks")
        financial += docs
    for name, docs in ((FINANCIAL_COLLECTION, financial), (STANDARDS_COLLECTION, standards_documents())):
        total, embedded = build_index(name, docs)
        print(f"{name}: {total} chunks ({embedded} newly embedded)")
