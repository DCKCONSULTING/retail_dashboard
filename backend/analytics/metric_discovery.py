from __future__ import annotations

import re
from typing import Any

from analytics.display_names import get_display_name_service
from analytics.joins import get_joinable_relationships
from analytics.models import DataRow, Dataset, DatasetColumn, MetricDefinition

IDENTIFIER_RE = re.compile(
    r"(^id$|_id$|id_|uuid|guid|sku|code$|_code$|number$|_no$|_num$)",
    re.I,
)
DATE_RE = re.compile(r"(date|time|timestamp|datetime|day|month|year)", re.I)
MEASURE_RE = re.compile(
    r"(qty|quantity|amount|price|total|cost|profit|revenue|sales|stock|level|"
    r"count|sum|avg|value|fee|tax|discount|weight|score|rate|balance)",
    re.I,
)
COMMON_DOMAINS = [
    "Sales",
    "Inventory",
    "Customers",
    "Suppliers",
    "Purchases",
    "Finance",
    "Marketing",
]


def _sample_values(dataset: Dataset, column: str, limit: int = 80) -> list[Any]:
    values: list[Any] = []
    for row in DataRow.objects.filter(dataset=dataset).order_by("row_index")[:limit]:
        raw = row.data.get(column)
        if raw is None:
            for key, value in row.data.items():
                if str(key).lower() == column.lower():
                    raw = value
                    break
        values.append(raw)
    return values


def _looks_like_date(values: list[Any]) -> bool:
    hits = 0
    checked = 0
    for value in values:
        if value is None or value == "":
            continue
        checked += 1
        text = str(value)
        if DATE_RE.search(text) or re.search(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}", text):
            hits += 1
    return checked > 0 and hits / checked >= 0.5


def classify_column(dataset: Dataset, column: DatasetColumn) -> str:
    name = column.original_name or ""
    inferred = (column.inferred_type or "").lower()
    values = _sample_values(dataset, column.original_name)
    non_null = [v for v in values if v is not None and v != ""]
    distinct = {str(v) for v in non_null}
    uniqueness = (len(distinct) / len(non_null)) if non_null else 0.0

    if column.user_override.get("semantic_type"):
        return str(column.user_override["semantic_type"])

    if inferred == "datetime" or DATE_RE.search(name) or _looks_like_date(values):
        return "date"

    # Measure-like names win over uniqueness heuristics (e.g. Quantity).
    if inferred in {"integer", "float", "number"} and MEASURE_RE.search(name):
        if IDENTIFIER_RE.search(name):
            return "identifier"
        return "measure"

    if IDENTIFIER_RE.search(name) or (
        uniqueness >= 0.95
        and inferred in {"string", "integer"}
        and "name" not in name.lower()
        and not MEASURE_RE.search(name)
    ):
        return "identifier"

    if inferred in {"integer", "float", "number"}:
        if inferred == "float":
            return "measure"
        # Integer without measure-like name: prefer identifier/dimension over measure
        if uniqueness >= 0.9:
            return "identifier"
        return "other"

    if inferred in {"string", "boolean"} or inferred == "":
        if 1 < len(distinct) <= max(40, int(0.5 * max(len(non_null), 1))):
            return "categorical"
        return "dimension" if non_null else "unknown"

    return "unknown"


def apply_column_classifications(dataset: Dataset) -> list[dict[str, Any]]:
    classified: list[dict[str, Any]] = []
    for column in dataset.columns.all():
        role = classify_column(dataset, column)
        column.semantic_type = role
        column.is_measure = role == "measure"
        column.is_dimension = role in {"dimension", "categorical", "date"}
        if not column.user_override:
            column.confidence = 0.82 if role in {"measure", "identifier", "date"} else 0.7
        column.save(
            update_fields=[
                "semantic_type",
                "is_measure",
                "is_dimension",
                "confidence",
            ]
        )
        classified.append(
            {
                "column": column.original_name,
                "role": role,
                "inferred_type": column.inferred_type,
            }
        )
    return classified


def _dimension_names(dataset: Dataset) -> list[str]:
    return list(
        dataset.columns.filter(is_dimension=True).values_list("original_name", flat=True)
    )


def _related_dimensions(user, dataset: Dataset) -> list[str]:
    dims = list(_dimension_names(dataset))
    for rel in get_joinable_relationships(user):
        if dataset.id not in {rel.source_dataset_id, rel.target_dataset_id}:
            continue
        other = (
            rel.target_dataset
            if rel.source_dataset_id == dataset.id
            else rel.source_dataset
        )
        for name in _dimension_names(other):
            label = f"{other.name}.{name}"
            if label not in dims:
                dims.append(label)
    return dims


def _upsert_metric(user, **kwargs) -> MetricDefinition:
    formula = kwargs["formula"]
    existing = MetricDefinition.objects.filter(user=user, formula=formula).first()
    defaults = dict(kwargs)
    # Never silently overwrite user-defined metric labels.
    if existing:
        meta = existing.metadata or {}
        if existing.created_by == "user" or meta.get("display_name_locked"):
            defaults.pop("name", None)
            defaults.pop("description", None)
    obj, _ = MetricDefinition.objects.update_or_create(
        user=user,
        formula=formula,
        defaults=defaults,
    )
    return obj


def discover_metrics_for_user(user) -> dict[str, Any]:
    datasets = list(
        Dataset.objects.filter(user=user).prefetch_related("columns")
    )
    created_or_updated: list[MetricDefinition] = []
    classifications: dict[int, list[dict[str, Any]]] = {}

    if not datasets:
        return {
            "datasets_inspected": 0,
            "metrics": [],
            "missing_domains": COMMON_DOMAINS,
            "message": "No datasets available for metric discovery.",
        }

    # Remove stale auto metrics whose source datasets no longer exist.
    valid_ids = {d.id for d in datasets}
    for metric in MetricDefinition.objects.filter(user=user, created_by="discovery"):
        sources = set(int(x) for x in (metric.source_datasets or []))
        if sources and not sources.intersection(valid_ids):
            metric.delete()

    for dataset in datasets:
        classifications[dataset.id] = apply_column_classifications(dataset)
        dataset.refresh_from_db()
        dims = _related_dimensions(user, dataset)

        # Always expose row count for each real dataset.
        created_or_updated.append(
            _upsert_metric(
                user,
                name=f"{dataset.name} · Row Count",
                description=f"Count of records in {dataset.name}.",
                formula=f"count_rows:{dataset.id}",
                source_datasets=[dataset.id],
                source_column="",
                aggregation="COUNT",
                available_dimensions=dims,
                confidence=0.95,
                format="number",
                created_by="discovery",
                metadata={
                    "source_dataset_name": dataset.name,
                    "source_dataset_id": dataset.id,
                    "column_role": "dataset",
                },
            )
        )

        for column in dataset.columns.all():
            role = column.semantic_type or "unknown"
            if role == "measure":
                aggregations = ["SUM", "AVG", "MIN", "MAX", "COUNT"]
                for agg in aggregations:
                    formula = f"{agg.lower()}:{column.original_name}@{dataset.id}"
                    svc = get_display_name_service()
                    metric_label = svc.format_metric_name(
                        column_name=column.original_name,
                        aggregation=agg.lower(),
                        override=column.display_name
                        or (column.user_override or {}).get("display_name"),
                    )
                    created_or_updated.append(
                        _upsert_metric(
                            user,
                            name=metric_label,
                            description=(
                                f"{metric_label} from "
                                f"{svc.format_dataset_name(dataset.name)}."
                            ),
                            formula=formula,
                            source_datasets=[dataset.id],
                            source_column=column.original_name,
                            aggregation=agg,
                            available_dimensions=dims,
                            confidence=float(column.confidence or 0.8),
                            format="currency"
                            if "price" in column.original_name.lower()
                            or "sales" in column.original_name.lower()
                            or "cost" in column.original_name.lower()
                            or "profit" in column.original_name.lower()
                            else "number",
                            created_by="discovery",
                            metadata={
                                "source_dataset_name": dataset.name,
                                "source_dataset_id": dataset.id,
                                "column_role": role,
                            },
                        )
                    )
            elif role in {"dimension", "categorical", "identifier"}:
                # COUNT DISTINCT only — never SUM/AVG identifiers.
                svc = get_display_name_service()
                distinct_label = svc.format_metric_name(
                    column_name=column.original_name,
                    aggregation="count_distinct",
                    override=column.display_name
                    or (column.user_override or {}).get("display_name"),
                )
                created_or_updated.append(
                    _upsert_metric(
                        user,
                        name=distinct_label,
                        description=(
                            f"{distinct_label} in "
                            f"{svc.format_dataset_name(dataset.name)}."
                        ),
                        formula=f"count_distinct:{column.original_name}@{dataset.id}",
                        source_datasets=[dataset.id],
                        source_column=column.original_name,
                        aggregation="COUNT DISTINCT",
                        available_dimensions=[
                            d for d in dims if d != column.original_name
                        ],
                        confidence=0.75 if role == "identifier" else 0.8,
                        format="number",
                        created_by="discovery",
                        metadata={
                            "source_dataset_name": dataset.name,
                            "source_dataset_id": dataset.id,
                            "column_role": role,
                        },
                    )
                )

        # Cross-dataset metrics only when confirmed/enabled relationships exist.
        joinable = get_joinable_relationships(user)
        related = [
            r
            for r in joinable
            if r.source_dataset_id == dataset.id or r.target_dataset_id == dataset.id
        ]
        seen_cross: set[str] = set()
        for rel in related:
            other = (
                rel.target_dataset
                if rel.source_dataset_id == dataset.id
                else rel.source_dataset
            )
            pair_key = tuple(sorted([dataset.id, other.id]))
            for column in other.columns.filter(is_measure=True):
                formula = (
                    f"sum:{column.original_name}@{other.id}"
                    f"|join:{pair_key[0]}:{pair_key[1]}"
                )
                if formula in seen_cross:
                    continue
                seen_cross.add(formula)
                created_or_updated.append(
                    _upsert_metric(
                        user,
                        name=f"SUM {column.original_name} via {other.name}",
                        description=(
                            f"Cross-dataset SUM of {column.original_name} using "
                            f"confirmed relationship {rel.source_column}→{rel.target_column}."
                        ),
                        formula=formula,
                        source_datasets=[dataset.id, other.id],
                        source_column=column.original_name,
                        aggregation="SUM",
                        available_dimensions=_related_dimensions(user, dataset),
                        confidence=min(0.9, float(rel.confidence or 0.6) + 0.1),
                        format="number",
                        created_by="discovery",
                        metadata={
                            "source_dataset_name": other.name,
                            "source_dataset_id": other.id,
                            "joined_from_dataset_id": dataset.id,
                            "relationship_id": rel.id,
                            "column_role": "measure",
                            "cross_dataset": True,
                        },
                    )
                )

    present_domains = {
        (d.domain or "").strip().lower()
        for d in datasets
        if (d.domain or "").strip() and (d.domain or "").lower() != "unclassified"
    }
    # Also infer from filenames/names
    for d in datasets:
        text = f"{d.name} {d.uploaded_file.original_filename}".lower()
        for domain in COMMON_DOMAINS:
            if domain.lower() in text:
                present_domains.add(domain.lower())

    missing = [d for d in COMMON_DOMAINS if d.lower() not in present_domains]

    metrics = list(
        MetricDefinition.objects.filter(user=user).order_by("name")
    )
    return {
        "datasets_inspected": len(datasets),
        "classifications": classifications,
        "metrics": metrics,
        "missing_domains": missing,
        "message": (
            "No metrics discovered yet"
            if not metrics
            else f"Discovered {len(metrics)} metrics from {len(datasets)} datasets."
        ),
    }
