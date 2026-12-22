from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class BusinessContextSchema(BaseModel):
    industry: str = ""
    business_model: list[str] = Field(default_factory=list)
    main_activities: list[str] = Field(default_factory=list)
    likely_data_domains: list[str] = Field(default_factory=list)
    relevant_terminology: list[str] = Field(default_factory=list)
    summary: str = ""


BUSINESS_CONTEXT_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "industry": {"type": "string"},
        "business_model": {"type": "array", "items": {"type": "string"}},
        "main_activities": {"type": "array", "items": {"type": "string"}},
        "likely_data_domains": {"type": "array", "items": {"type": "string"}},
        "relevant_terminology": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": [
        "industry",
        "business_model",
        "main_activities",
        "likely_data_domains",
        "relevant_terminology",
        "summary",
    ],
}


class DiscoveredColumnSchema(BaseModel):
    original_name: str
    normalized_name: str = ""
    inferred_type: str = "string"
    semantic_type: str = ""
    description: str = ""
    is_dimension: bool = False
    is_measure: bool = False
    confidence: float = 0.0

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, value: float) -> float:
        return max(0.0, min(1.0, float(value)))


class DiscoveredMetricSchema(BaseModel):
    name: str
    description: str = ""
    formula: str = ""
    format: str = "number"


class DiscoveredDatasetSchema(BaseModel):
    source_sheet: str = ""
    name: str
    domain: str = "unclassified"
    description: str = ""
    confidence: float = 0.0
    filename_conflict: bool = False
    discovery_status: str = "classified"
    quality_warnings: list[str] = Field(default_factory=list)
    columns: list[DiscoveredColumnSchema] = Field(default_factory=list)
    suggested_metrics: list[DiscoveredMetricSchema] = Field(default_factory=list)
    suggested_dimensions: list[str] = Field(default_factory=list)

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, value: float) -> float:
        return max(0.0, min(1.0, float(value)))

    @field_validator("discovery_status")
    @classmethod
    def normalize_status(cls, value: str) -> str:
        allowed = {"classified", "unclassified", "conflict"}
        value = (value or "unclassified").lower()
        return value if value in allowed else "unclassified"


class DiscoveredRelationshipSchema(BaseModel):
    source_sheet: str = ""
    source_column: str
    target_sheet: str = ""
    target_column: str
    relationship_type: str = "possible_join"
    confidence: float = 0.0


class DiscoveryResultSchema(BaseModel):
    datasets: list[DiscoveredDatasetSchema] = Field(default_factory=list)
    relationships: list[DiscoveredRelationshipSchema] = Field(default_factory=list)


DISCOVERY_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "datasets": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "source_sheet": {"type": "string"},
                    "name": {"type": "string"},
                    "domain": {"type": "string"},
                    "description": {"type": "string"},
                    "confidence": {"type": "number"},
                    "filename_conflict": {"type": "boolean"},
                    "discovery_status": {"type": "string"},
                    "quality_warnings": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "columns": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "original_name": {"type": "string"},
                                "normalized_name": {"type": "string"},
                                "inferred_type": {"type": "string"},
                                "semantic_type": {"type": "string"},
                                "description": {"type": "string"},
                                "is_dimension": {"type": "boolean"},
                                "is_measure": {"type": "boolean"},
                                "confidence": {"type": "number"},
                            },
                            "required": ["original_name"],
                        },
                    },
                    "suggested_metrics": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "description": {"type": "string"},
                                "formula": {"type": "string"},
                                "format": {"type": "string"},
                            },
                            "required": ["name"],
                        },
                    },
                    "suggested_dimensions": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["name", "columns"],
            },
        },
        "relationships": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "source_sheet": {"type": "string"},
                    "source_column": {"type": "string"},
                    "target_sheet": {"type": "string"},
                    "target_column": {"type": "string"},
                    "relationship_type": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["source_column", "target_column"],
            },
        },
    },
    "required": ["datasets"],
}
