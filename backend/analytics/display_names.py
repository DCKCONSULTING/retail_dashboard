from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

# Configurable abbreviation dictionary (uppercase keys).
ABBREVIATIONS: dict[str, str] = {
    "ID": "ID",
    "SKU": "SKU",
    "UUID": "UUID",
    "GUID": "GUID",
    "QTY": "Quantity",
    "AVG": "Average",
    "MIN": "Minimum",
    "MAX": "Maximum",
    "NET": "Net",
    "GROSS": "Gross",
    "PCT": "Percentage",
    "PCTG": "Percentage",
    "YOY": "Year over Year",
    "MOM": "Month over Month",
    "YTD": "Year to Date",
    "MTD": "Month to Date",
    "MYR": "MYR",
    "USD": "USD",
    "EUR": "EUR",
    "GBP": "GBP",
    "SGD": "SGD",
    "AED": "AED",
    "JPY": "JPY",
    "CNY": "CNY",
    "AUD": "AUD",
    "CAD": "CAD",
    "KG": "kg",
    "KM": "km",
    "CM": "cm",
    "MM": "mm",
    "LB": "lb",
    "OZ": "oz",
    "PCS": "pcs",
    "PCTAGE": "Percentage",
}

CURRENCY_CODES = {"MYR", "USD", "EUR", "GBP", "SGD", "AED", "JPY", "CNY", "AUD", "CAD"}
UNIT_CODES = {"KG", "KM", "CM", "MM", "LB", "OZ", "PCS"}

AGGREGATION_LABELS = {
    "sum": "Total",
    "avg": "Average",
    "average": "Average",
    "min": "Minimum",
    "max": "Maximum",
    "count": "Count",
    "count_distinct": "Unique",
    "countdistinct": "Unique",
}

_CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_SPLIT_RE = re.compile(r"[_\-\s]+")
_MULTI_SPACE = re.compile(r"\s+")


def _tokenize(raw: str) -> list[str]:
    text = (raw or "").strip()
    if not text:
        return []
    # Split camel/Pascal boundaries first.
    text = _CAMEL_RE.sub(" ", text)
    # Separators to spaces
    text = _SPLIT_RE.sub(" ", text)
    text = _MULTI_SPACE.sub(" ", text).strip()
    return [t for t in text.split(" ") if t]


def _title_token(token: str) -> str:
    upper = token.upper()
    if upper in ABBREVIATIONS:
        return ABBREVIATIONS[upper]
    # Keep short all-caps tokens that look like codes
    if token.isupper() and 2 <= len(token) <= 4 and upper not in ABBREVIATIONS:
        return token
    if token.isdigit():
        return token
    return token[:1].upper() + token[1:].lower() if token else token


def _extract_unit_suffix(tokens: list[str]) -> tuple[list[str], str | None]:
    if not tokens:
        return tokens, None
    last = tokens[-1].upper()
    if last in CURRENCY_CODES or last in UNIT_CODES:
        display = ABBREVIATIONS.get(last, last if last in CURRENCY_CODES else last.lower())
        return tokens[:-1], display
    return tokens, None


class DisplayNameService:
    """Deterministic human-readable labels for technical identifiers."""

    def __init__(self, abbreviations: dict[str, str] | None = None):
        self.abbreviations = {**(abbreviations or {}), **ABBREVIATIONS}

    @staticmethod
    def looks_technical(name: str) -> bool:
        text = (name or "").strip()
        if not text:
            return False
        if re.search(r"[_\-]", text):
            return True
        if re.search(r"[a-z][A-Z]", text):
            return True
        return False

    def format_column_name(
        self,
        name: str,
        *,
        override: str | None = None,
        include_unit_parens: bool = True,
    ) -> str:
        if override and override.strip():
            return override.strip()
        # Already humanized labels should pass through unchanged.
        if not self.looks_technical(name) and " " in (name or ""):
            return (name or "").strip()
        tokens = _tokenize(name)
        if not tokens:
            return name or ""
        core, unit = _extract_unit_suffix(tokens)
        words = [_title_token(t) for t in (core or tokens)]
        # If unit was extracted from last token, rebuild; else title all
        if unit and core:
            label = _MULTI_SPACE.sub(" ", " ".join(words)).strip()
            if include_unit_parens:
                return f"{label} ({unit})" if label else str(unit)
            return f"{label} {unit}".strip()
        return _MULTI_SPACE.sub(" ", " ".join(_title_token(t) for t in tokens)).strip()

    def format_dataset_name(self, name: str, *, override: str | None = None) -> str:
        if override and override.strip():
            return override.strip()
        # Keep file extensions soft: "Fact_Sales.csv / csv" style often already cleaned
        cleaned = re.sub(r"\.(csv|xlsx|xls|json)$", "", name or "", flags=re.I)
        cleaned = cleaned.replace(" / csv", "").replace(" / xlsx", "")
        return self.format_column_name(cleaned, include_unit_parens=False)

    def format_aggregation_name(self, aggregation: str) -> str:
        key = (aggregation or "").strip().lower().replace(" ", "_")
        return AGGREGATION_LABELS.get(key, key.replace("_", " ").title() or "Value")

    _AGG_EXPR_RE = re.compile(
        r"^\s*(SUM|AVG|AVERAGE|MIN|MAX|COUNT|COUNT_DISTINCT|COUNTDISTINCT)\s*\(\s*([^)]+)\s*\)\s*$",
        re.I,
    )

    def parse_aggregation_expression(self, expression: str) -> tuple[str | None, str]:
        """Parse SUM(col) / AVG(col) style expressions into (agg, column)."""
        text = (expression or "").strip()
        match = self._AGG_EXPR_RE.match(text)
        if not match:
            return None, text
        agg = match.group(1).lower().replace(" ", "_")
        if agg == "average":
            agg = "avg"
        if agg == "countdistinct":
            agg = "count_distinct"
        return agg, match.group(2).strip()

    def format_metric_name(
        self,
        *,
        column_name: str,
        aggregation: str | None = None,
        override: str | None = None,
        metric_name: str | None = None,
    ) -> str:
        if override and override.strip():
            return override.strip()
        if metric_name and metric_name.strip() and not re.search(
            r"[_]|avg of|sum of|count of", metric_name, re.I
        ):
            # Prefer existing polished metric names; still normalize separators.
            return self.format_column_name(metric_name, include_unit_parens=True)

        # Allow callers to pass a raw aggregation expression as column_name.
        parsed_agg, parsed_col = self.parse_aggregation_expression(column_name)
        if parsed_agg:
            aggregation = aggregation or parsed_agg
            column_name = parsed_col

        col = self.format_column_name(column_name, include_unit_parens=True)
        agg = (aggregation or "").lower().replace(" ", "_")
        if not agg:
            return col

        # Special natural phrasing
        if agg in {"count_distinct", "countdistinct"}:
            # Unique Customers / Unique Products
            base = col
            if base.upper().endswith(" ID"):
                base = base[:-3].strip()
            # pluralize lightly
            if not base.lower().endswith("s"):
                base = f"{base}s"
            return f"Unique {base}"
        if agg == "count":
            if col.upper().endswith(" ID"):
                entity = col[:-3].strip()
                return f"{entity} Count"
            return f"{col} Count"
        if agg == "min":
            return f"Earliest {col}" if re.search(r"date|time", column_name, re.I) else f"Minimum {col}"
        if agg == "max":
            return f"Latest {col}" if re.search(r"date|time", column_name, re.I) else f"Maximum {col}"
        if agg in {"sum"}:
            return f"Total {col}"
        if agg in {"avg", "average"}:
            return f"Average {col}"
        return f"{self.format_aggregation_name(agg)} {col}"

    def format_dimension_name(self, name: str, *, override: str | None = None) -> str:
        return self.format_column_name(name, override=override, include_unit_parens=True)

    def format_filter_label(
        self,
        column_name: str,
        *,
        dataset_name: str | None = None,
        override: str | None = None,
        include_dataset: bool = False,
    ) -> str:
        col = self.format_column_name(column_name, override=override)
        if include_dataset and dataset_name:
            return f"{self.format_dataset_name(dataset_name)} · {col}"
        return col

    def format_chart_label(self, name: str, *, override: str | None = None) -> str:
        return self.format_column_name(name, override=override)

    def format_table_header(self, name: str, *, override: str | None = None) -> str:
        return self.format_column_name(name, override=override)

    def format_currency_label(self, code: str) -> str:
        upper = (code or "").upper()
        return self.abbreviations.get(upper, upper)

    def format_widget_title(
        self,
        *,
        template: str | None = None,
        column_name: str | None = None,
        aggregation: str | None = None,
        dimension: str | None = None,
        dataset_name: str | None = None,
        kind: str | None = None,
        override: str | None = None,
    ) -> str:
        if override and override.strip():
            return override.strip()
        if template:
            return template

        measure = (
            self.format_metric_name(
                column_name=column_name or "",
                aggregation=aggregation,
            )
            if column_name
            else ""
        )
        dim = self.format_dimension_name(dimension) if dimension else ""
        ds = self.format_dataset_name(dataset_name) if dataset_name else ""

        kind = (kind or "").lower()
        if kind in {"trend", "over_time"} and measure:
            return f"{measure} over time"
        if kind in {"breakdown", "by"} and measure and dim:
            return f"{measure} by {dim}"
        if kind == "ranking" and dim:
            return f"Top {dim}"
        if kind == "count_by" and dim:
            return f"Records by {dim}"
        if kind == "table" and ds:
            return f"{ds} detail"
        if kind == "alert_nulls" and column_name:
            return f"Missing values in {self.format_column_name(column_name)}"
        if kind == "alert_dupes" and column_name:
            return f"Duplicate {self.format_column_name(column_name)}"
        if measure:
            return measure
        if ds:
            return ds
        return "Untitled"

    def enrich_column_payload(self, col: Any) -> dict[str, Any]:
        """Attach display_name alongside technical identifiers for AI/API."""
        original = getattr(col, "original_name", None) or col.get("name") or col.get("original_name")
        override = None
        if hasattr(col, "display_name") and col.display_name:
            override = col.display_name
        elif hasattr(col, "user_override"):
            override = (col.user_override or {}).get("display_name")
        elif isinstance(col, dict):
            override = col.get("display_name") or (col.get("user_override") or {}).get(
                "display_name"
            )
        return {
            "column_name": original,
            "display_name": self.format_column_name(original or "", override=override),
            "data_type": getattr(col, "inferred_type", None)
            or (col.get("type") if isinstance(col, dict) else "")
            or "",
            "semantic_type": getattr(col, "semantic_type", None)
            or (col.get("semantic_type") if isinstance(col, dict) else "")
            or "",
        }


@lru_cache(maxsize=1)
def get_display_name_service() -> DisplayNameService:
    return DisplayNameService()


def column_display_name(column) -> str:
    svc = get_display_name_service()
    override = getattr(column, "display_name", "") or None
    if not override:
        override = (getattr(column, "user_override", None) or {}).get("display_name")
    return svc.format_column_name(column.original_name, override=override)
