"""Tools the orchestrating agent can call.

Numbers come from deterministic code (get_metrics / get_risk_signals); vector
search is only for what isn't precomputed: source wording and narrative text.
"""

import json

from langchain_core.tools import tool

from src.ingestion.loader import PROJECT_ROOT, load_companies
from src.metrics.overview import METRICS, company_metrics, company_profile
from src.rag.ingest import FINANCIAL_COLLECTION, STANDARDS_COLLECTION
from src.rag.vectorstore import get_collection


def _format_value(value: float | None, unit: str) -> str:
    if value is None:
        return "未披露/无法计算"
    if unit == "usd":
        return f"{value / 1e8:.1f}亿美元"
    if unit == "percent":
        return f"{value:.2%}"
    return f"{value:.2f}倍"


def _format_results(results) -> str:
    docs = results["documents"][0]
    metas = results["metadatas"][0]
    if not docs:
        return "未找到相关内容。"
    lines = []
    for doc, meta in zip(docs, metas):
        source = ", ".join(f"{k}={v}" for k, v in meta.items())
        lines.append(f"[来源: {source}]\n{doc}")
    return "\n\n".join(lines)


def _unknown_company(company_id: str) -> str | None:
    known = list(load_companies())
    if company_id and company_id not in known:
        return f"未知公司 '{company_id}'，可选: {', '.join(known)}"
    return None


@tool
def get_metrics(company_id: str = "", fiscal_year: int = 2025) -> str:
    """获取已计算好的财务指标：营收、净利润、现金流、研发费用、总资产（均已折算为美元），
    以及毛利率、净利率、ROE、资产负债率、流动比率、同比增速等。
    company_id 填 'tesla'/'xiaomi'/'byd'；留空返回三家公司，用于跨公司对比。"""
    if error := _unknown_company(company_id):
        return error
    blocks = []
    for cid in [company_id] if company_id else load_companies():
        profile = company_profile(cid)
        years = company_metrics(cid)
        header = f"{profile['name_zh']} FY{fiscal_year}（{profile['standard']}，{profile['report_type']}三大报表）"
        if fiscal_year not in years:
            blocks.append(f"{header}: 无数据，可用年份 {sorted(years)}")
            continue
        lines = [
            f"  {label}: {_format_value(years[fiscal_year][key], unit)}"
            for key, (label, unit) in METRICS.items()
        ]
        blocks.append("\n".join([header, *lines]))
    return "\n\n".join(blocks)


@tool
def get_risk_signals(company_id: str) -> str:
    """获取一家公司（'tesla'/'xiaomi'/'byd'）的完整风险报告：量化规则信号、审计意见、
    年报叙述章节中的语义风险信号及原文依据。"""
    if error := _unknown_company(company_id):
        return error
    path = PROJECT_ROOT / "data" / "interim" / company_id / "risk_report.json"
    if not path.exists():
        return f"{company_id} 尚未生成风险报告。"
    return json.dumps(json.loads(path.read_text(encoding="utf-8")), ensure_ascii=False)


@tool
def search_financial_data(query: str, company_id: str = "") -> str:
    """语义检索年报原文片段、报表科目的原始名称与原币种数值。用于 get_metrics 没有覆盖的
    具体科目或需要引用原文的问题。company_id 可选 'tesla'/'xiaomi'/'byd'，留空搜索全部。"""
    if error := _unknown_company(company_id):
        return error
    collection = get_collection(FINANCIAL_COLLECTION)
    where = {"company_id": company_id} if company_id else None
    return _format_results(collection.query(query_texts=[query], n_results=5, where=where))


@tool
def search_accounting_standards(query: str) -> str:
    """检索 US GAAP / HKFRS(IFRS) / CAS / SFRS(I) 会计准则对比讲解内容。"""
    collection = get_collection(STANDARDS_COLLECTION)
    return _format_results(collection.query(query_texts=[query], n_results=3))


TOOLS = [get_metrics, get_risk_signals, search_financial_data, search_accounting_standards]
