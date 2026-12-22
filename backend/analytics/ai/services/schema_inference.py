from __future__ import annotations

import re


def normalize_column_name(name: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "_", (name or "").strip().lower())
    value = re.sub(r"_+", "_", value).strip("_")
    return value or "column"


def heuristic_semantic_type(column_name: str, inferred_type: str) -> str:
    name = (column_name or "").lower()
    if any(token in name for token in ("date", "time", "timestamp")):
        return "date"
    if any(token in name for token in ("price", "amount", "total", "cost", "revenue", "salary")):
        return "monetary"
    if any(token in name for token in ("qty", "quantity", "count", "units", "stock")):
        return "quantity"
    if any(token in name for token in ("id", "code", "sku", "number", "no")):
        return "identifier"
    if inferred_type in {"integer", "float", "number"}:
        return "measure_candidate"
    return "attribute"
