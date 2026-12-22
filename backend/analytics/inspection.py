from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from analytics.ai.services.schema_inference import normalize_column_name


SAMPLE_ROWS = 8


def _infer_type(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_integer_dtype(series):
        return "integer"
    if pd.api.types.is_float_dtype(series):
        return "float"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    return "string"


def _sheet_inspection(df: pd.DataFrame, sheet_name: str) -> dict[str, Any]:
    df = df.copy()
    df.columns = [str(c) if str(c).strip() else f"Unnamed_{i}" for i, c in enumerate(df.columns)]
    columns = []
    empty_columns = []
    seen: dict[str, int] = {}
    duplicate_columns = []

    for idx, col in enumerate(df.columns):
        count = seen.get(col, 0)
        seen[col] = count + 1
        if count:
            duplicate_columns.append(col)
        series = df.iloc[:, idx]
        non_null = series.dropna()
        if non_null.empty:
            empty_columns.append(col)
        columns.append(
            {
                "original_name": col,
                "normalized_name": normalize_column_name(col),
                "inferred_type": _infer_type(series),
                "null_count": int(series.isna().sum()),
                "sample_values": [
                    None if pd.isna(v) else (v.isoformat() if hasattr(v, "isoformat") else v)
                    for v in non_null.head(5).tolist()
                ],
            }
        )

    sample = df.head(SAMPLE_ROWS).where(pd.notnull(df), None)
    sample_records = []
    for record in sample.to_dict(orient="records"):
        cleaned = {}
        for key, value in record.items():
            if hasattr(value, "isoformat"):
                cleaned[key] = value.isoformat()
            else:
                cleaned[key] = value
        sample_records.append(cleaned)

    return {
        "sheet_name": sheet_name,
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "columns": columns,
        "empty_columns": empty_columns,
        "duplicate_columns": sorted(set(duplicate_columns)),
        "sample_rows": sample_records,
    }


def inspect_workbook(path: str | Path, original_filename: str) -> dict[str, Any]:
    path = Path(path)
    suffix = path.suffix.lower()
    sheets: list[dict[str, Any]] = []

    if suffix == ".csv":
        df = pd.read_csv(path)
        sheets.append(_sheet_inspection(df, sheet_name="csv"))
    elif suffix in {".xlsx", ".xls"}:
        workbook = pd.read_excel(path, sheet_name=None, engine=None)
        for sheet_name, df in workbook.items():
            sheets.append(_sheet_inspection(df, sheet_name=str(sheet_name)))
    else:
        raise ValueError(f"Unsupported file type: {suffix}")

    return {
        "original_filename": original_filename,
        "file_extension": suffix.lstrip("."),
        "sheet_count": len(sheets),
        "sheets": sheets,
    }


def iter_sheet_rows(path: str | Path, sheet_name: str | None = None):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(path)
        yield "csv", df
        return

    workbook = pd.read_excel(path, sheet_name=None, engine=None)
    for name, df in workbook.items():
        if sheet_name and str(name) != sheet_name:
            continue
        yield str(name), df
