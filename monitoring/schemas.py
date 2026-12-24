from typing import Any
from pydantic import BaseModel, Field

class Check(BaseModel):
    id: str
    status: str
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict)

class Alert(BaseModel):
    id: str
    severity: str
    message: str

class HealthResponse(BaseModel):
    overall_status: str
    checked_at_utc: str
    checks: list[Check]
    alerts: list[Alert]
    pipeline: dict[str, Any]
    database: dict[str, Any]
    dbt: dict[str, Any]
