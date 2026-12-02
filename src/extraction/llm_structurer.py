import json
import os
import time

from langchain_openai import ChatOpenAI

from src.ingestion.loader import PROJECT_ROOT

MAX_RETRIES = 4
RETRY_BACKOFF_SECONDS = 5

PROVIDER_ENV = {
    "glm": ("GLM_API_KEY", "GLM_BASE_URL", "GLM_MODEL"),
    "qwen": ("QWEN_API_KEY", "QWEN_BASE_URL", "QWEN_MODEL"),
}

PROMPT_TEMPLATE = """You are extracting line items from a financial statement.

Below is a {statement} rendered from a PDF as Markdown tables. Extract every
line item into a JSON array. For each line item return an object with:
- "label_original": the line item label as it appears in the source (keep
  the original language if non-English)
- "label_standard": your best-guess standardized English field name,
  snake_case (e.g. "revenue", "net_income", "total_assets")
- "values": an object mapping each reporting period found in the table
  (e.g. "2025", "2024") to its numeric value (as a number, not a string;
  strip currency symbols, commas, and parenthesis-negatives -> negative numbers)

Return ONLY a JSON array, no prose, no markdown code fences.

--- SOURCE ---
{markdown}
"""


def get_llm(provider: str = "glm") -> ChatOpenAI:
    key_var, base_var, model_var = PROVIDER_ENV[provider]
    api_key = os.environ[key_var]
    base_url = os.environ[base_var]
    model = os.environ[model_var]
    return ChatOpenAI(
        model=model, api_key=api_key, base_url=base_url, temperature=0, max_tokens=8192
    )


def _parse_json_array(content: str) -> list[dict]:
    content = content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.startswith("json"):
            content = content[4:]
    return json.loads(content)


def structure_statement(company_id: str, statement: str, provider: str = "glm") -> list[dict]:
    markdown_path = PROJECT_ROOT / "data" / "interim" / company_id / f"{statement}.md"
    markdown = markdown_path.read_text(encoding="utf-8")

    prompt = PROMPT_TEMPLATE.format(statement=statement, markdown=markdown)
    llm = get_llm(provider)

    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        response = llm.invoke(prompt)
        try:
            return _parse_json_array(response.content)
        except (json.JSONDecodeError, AttributeError) as exc:
            last_error = exc
            finish_reason = response.response_metadata.get("finish_reason")
            print(
                f"  [retry {attempt}/{MAX_RETRIES}] empty/invalid response "
                f"(finish_reason={finish_reason}): {exc}",
                flush=True,
            )
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)
    raise RuntimeError(
        f"{provider}/{statement} for {company_id} failed after {MAX_RETRIES} attempts"
    ) from last_error


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")

    company_id = sys.argv[1] if len(sys.argv) > 1 else "tesla"
    statement = sys.argv[2] if len(sys.argv) > 2 else "income_statement"
    provider = sys.argv[3] if len(sys.argv) > 3 else "glm"

    items = structure_statement(company_id, statement, provider)
    print(json.dumps(items, indent=2, ensure_ascii=False))
    print(f"\n{len(items)} line items extracted.")
