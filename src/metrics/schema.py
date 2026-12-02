from enum import Enum
from typing import Optional

import yaml
from pydantic import BaseModel

from src.ingestion.loader import PROJECT_ROOT

CANONICAL_SCHEMA_PATH = PROJECT_ROOT / "configs" / "canonical_schema.yaml"


class PeriodType(str, Enum):
    ANNUAL = "annual"
    INTERIM_HALF_YEAR = "interim_half_year"
    INTERIM_QUARTER = "interim_quarter"


class PeriodBasis(str, Enum):
    POINT_IN_TIME = "point_in_time"  # balance sheet: a snapshot, not a flow over time
    DISCRETE = "discrete"  # a standalone period, e.g. a single quarter's 3 months
    YTD = "ytd"  # cumulative from the start of the fiscal year to period end


class Period(BaseModel):
    key: str
    label_in_source: str
    period_end_date: Optional[str] = None
    fiscal_year: Optional[int] = None
    period_type: PeriodType
    period_basis: PeriodBasis
    period_months: Optional[int] = None  # None for point_in_time (balance sheet)
    is_comparative: bool = False


class LineItem(BaseModel):
    label_original: str
    label_standard: str
    is_canonical: bool
    values: dict[str, Optional[float]]  # period key -> value


class StructuredStatement(BaseModel):
    company_id: str
    statement: str
    periods: list[Period]
    line_items: list[LineItem]


def load_canonical_schema() -> dict:
    with open(CANONICAL_SCHEMA_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def canonical_fields_for(statement: str) -> dict[str, str]:
    """Return {field_name: description} for the given statement type."""
    schema = load_canonical_schema()
    return {name: info["description"] for name, info in schema[statement].items()}
