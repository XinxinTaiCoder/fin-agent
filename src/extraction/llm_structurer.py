import json
import os
import time

import openai
from langchain_openai import ChatOpenAI
from pydantic import ValidationError

from src.ingestion.loader import PROJECT_ROOT
from src.metrics.schema import StructuredStatement, canonical_fields_for

MAX_RETRIES = 4
RETRY_BACKOFF_SECONDS = 5

PROVIDER_ENV = {
    "glm": ("GLM_API_KEY", "GLM_BASE_URL", "GLM_MODEL"),
    "qwen": ("QWEN_API_KEY", "QWEN_BASE_URL", "QWEN_MODEL"),
    "deepseek": ("DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL"),
    "gemini": ("GEMINI_API_KEY", "GEMINI_BASE_URL", "GEMINI_MODEL"),
}

PROMPT_TEMPLATE = """You are extracting line items from a financial statement, for a \
system that compares many companies across different accounting standards \
(US GAAP, HKFRS/IFRS, China ASBE/CAS, Singapore SFRS(I)) and different \
reporting frequencies (annual, half-year, quarterly).

Below is a {statement} rendered from a PDF as Markdown tables. Return a \
single JSON object with two keys: "periods" and "line_items".

### "periods"

List every distinct reporting period/column found in the table ONCE (don't \
repeat this per line item). For each period, return an object with:
- "key": a short id you invent, e.g. "P1", "P2" (used to reference this \
  period from line_items)
- "label_in_source": the column header text as it appears in the source \
  (e.g. "Year Ended December 31, 2025", "本年累计金额", "Three Months Ended \
  30 June 2025")
- "period_end_date": ISO date "YYYY-MM-DD" if determinable, else null
- "fiscal_year": the fiscal year as an integer, if determinable, else null
- "period_type": one of "annual", "interim_half_year", "interim_quarter"
- "period_basis": one of:
    - "point_in_time" — a balance-sheet snapshot (no duration)
    - "discrete" — a standalone period with no cumulation, e.g. a single \
      quarter's 3 months reported alone (common in US 10-Q, A-share 本期金额)
    - "ytd" — cumulative from the start of the fiscal year to period end \
      (e.g. a 9-month figure in a Q3 report; A-share 本年累计金额; a 6-month \
      half-year report is also "ytd" with period_months=6)
- "period_months": the number of months the period covers (3, 6, 9, or 12), \
  or null for "point_in_time"
- "is_comparative": true if this is a prior-year comparative column rather \
  than the primary reporting period

### "line_items"

One entry per line item in the table, each an object with:
- "label_original": the line item label exactly as it appears in the source \
  (keep the original language if non-English)
- "label_standard": the BEST-matching field name from the controlled \
  vocabulary below. If nothing fits well, invent a short snake_case name \
  instead and set "is_canonical" to false — do not force a bad match.
- "is_canonical": true if label_standard is one of the vocabulary fields \
  below, false if you invented a name because nothing fit. Judge by \
  meaning, not wording: "Accumulated losses" is retained_earnings, \
  "Borrowings" under current liabilities is short_term_borrowings. A line \
  that only partly overlaps a field (e.g. "Restricted cash" vs \
  cash_and_equivalents) gets an invented name instead.

Rules:
- Each vocabulary field is used by AT MOST ONE line item. When two lines \
  would fit the same field (e.g. "Notes payable" under both non-current \
  and current liabilities), give it to the line whose section matches the \
  field and invent names for the others.
- Subtotal rows are line items even when the source row has no label \
  (only numbers right after a group of items, e.g. under "Current \
  assets"). Name them from the group they total — label_original \
  "(subtotal) Current assets", label_standard total_current_assets.
- "values": an object mapping each period "key" (from the periods list \
  above) to its numeric value for that line item (as a number, not a \
  string; strip currency symbols/commas; parenthesized numbers are negative)

### Controlled vocabulary for label_standard (statement: {statement})

{vocabulary}

Return ONLY the JSON object, no prose, no markdown code fences.

--- SOURCE ---
{markdown}
"""


def _format_vocabulary(statement: str) -> str:
    fields = canonical_fields_for(statement)
    return "\n".join(f"- {name}: {desc}" for name, desc in fields.items())


def get_llm(provider: str = "glm") -> ChatOpenAI:
    key_var, base_var, model_var = PROVIDER_ENV[provider]
    api_key = os.environ[key_var]
    base_url = os.environ[base_var]
    model = os.environ[model_var]
    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=0,
        max_tokens=8192,
        timeout=180,  # fail fast on a stuck connection instead of hanging for hours
        max_retries=0,  # we do our own retry loop below, with visible logging
    )


def _parse_json_object(content: str) -> dict:
    content = content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.startswith("json"):
            content = content[4:]
    return json.loads(content)


def structure_statement(
    company_id: str, statement: str, provider: str = "glm", suffix: str = ""
) -> StructuredStatement:
    """`suffix` selects a supplementary filing's Markdown (see
    loader.report_sources); "" is the primary filing."""
    markdown_path = PROJECT_ROOT / "data" / "interim" / company_id / f"{statement}{suffix}.md"
    markdown = markdown_path.read_text(encoding="utf-8")

    prompt = PROMPT_TEMPLATE.format(
        statement=statement, vocabulary=_format_vocabulary(statement), markdown=markdown
    )
    llm = get_llm(provider)

    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = llm.invoke(prompt)
            parsed = _parse_json_object(response.content)
            return StructuredStatement(
                company_id=company_id, statement=statement, **parsed
            )
        except (
            json.JSONDecodeError,
            AttributeError,
            ValidationError,
            openai.APIConnectionError,
            openai.APITimeoutError,
            openai.RateLimitError,
        ) as exc:
            last_error = exc
            # Rate limits need a much longer cooldown than a flaky/empty response.
            backoff = 45 * attempt if isinstance(exc, openai.RateLimitError) else RETRY_BACKOFF_SECONDS * attempt
            print(
                f"  [retry {attempt}/{MAX_RETRIES}] {type(exc).__name__}: {exc} "
                f"(waiting {backoff}s)",
                flush=True,
            )
            if attempt < MAX_RETRIES:
                time.sleep(backoff)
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

    result = structure_statement(company_id, statement, provider)
    print(result.model_dump_json(indent=2))
    print(f"\n{len(result.periods)} periods, {len(result.line_items)} line items extracted.")
