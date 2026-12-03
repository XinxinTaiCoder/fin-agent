import os

from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI

from src.rag.ingest import FINANCIAL_COLLECTION, STANDARDS_COLLECTION
from src.rag.vectorstore import get_collection

SYSTEM_PROMPT = """你是一个财报分析助手，覆盖特斯拉（美股/US GAAP）、小米（港股/HKFRS）、\
比亚迪（A+H股/CAS）2025年报。

规则：
1. 查具体数字/财务数据，用 search_financial_data 工具检索，不要凭记忆编数字。
2. 回答时必须说明数据来源（公司 + 报表/章节），让用户能溯源。
3. 如果问题涉及"为什么不同准则处理方式不一样"，用 search_accounting_standards \
   工具检索准则讲解内容。
4. 如果检索结果里没有能回答问题的信息，直接说"没有找到相关数据"，不要编造。
5. 本工具仅用于财报信息整理与教育/研究目的，不构成投资建议。
"""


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


@tool
def search_financial_data(query: str, company_id: str = "") -> str:
    """检索三家公司（tesla/xiaomi/byd）的财务数据、风险信号、MD&A/审计报告原文片段。
    company_id 可选，填 'tesla'/'xiaomi'/'byd' 可限定公司，留空则搜索全部。"""
    collection = get_collection(FINANCIAL_COLLECTION)
    where = {"company_id": company_id} if company_id else None
    results = collection.query(query_texts=[query], n_results=5, where=where)
    return _format_results(results)


@tool
def search_accounting_standards(query: str) -> str:
    """检索 US GAAP / HKFRS(IFRS) / CAS / SFRS(I) 会计准则对比讲解内容。"""
    collection = get_collection(STANDARDS_COLLECTION)
    results = collection.query(query_texts=[query], n_results=3)
    return _format_results(results)


def get_agent():
    # Gemini's OpenAI-compatibility endpoint doesn't round-trip the
    # "thought_signature" multi-turn tool calling needs (400 on the 2nd
    # turn), so the chatbot uses the native Google integration instead —
    # unlike the extraction pipeline (single-turn calls, no tool loop),
    # which works fine through langchain-openai.
    llm = ChatGoogleGenerativeAI(
        model=os.environ["GEMINI_MODEL"],
        google_api_key=os.environ["GEMINI_API_KEY"],
    )
    return create_agent(
        llm,
        tools=[search_financial_data, search_accounting_standards],
        system_prompt=SYSTEM_PROMPT,
    )


def ask(question: str) -> str:
    agent = get_agent()
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    content = result["messages"][-1].content
    if isinstance(content, str):
        return content
    # Gemini's native integration returns content as a list of blocks
    # (text + a thought_signature block) rather than a plain string.
    return "\n".join(block["text"] for block in content if block.get("type") == "text")


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv

    from src.ingestion.loader import PROJECT_ROOT

    load_dotenv(PROJECT_ROOT / ".env")

    question = sys.argv[1] if len(sys.argv) > 1 else "特斯拉2025年的毛利率是多少？"
    print(ask(question))
