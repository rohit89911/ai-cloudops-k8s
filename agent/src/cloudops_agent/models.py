"""Data models: Alertmanager payload, analysis, actions and incidents."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ActionType = Literal["restart_deployment", "scale_deployment", "delete_pod", "none"]
IncidentStatus = Literal[
    "analyzing",
    "awaiting_approval",
    "executed",
    "dry_run",
    "rejected",
    "no_action",
    "failed",
    "resolved",
]


class Alert(BaseModel):
    status: str = "firing"
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: str | None = None
    fingerprint: str | None = None


class AlertmanagerPayload(BaseModel):
    alerts: list[Alert] = Field(default_factory=list)


class Action(BaseModel):
    type: ActionType
    namespace: str = ""
    name: str = ""
    replicas: int | None = None
    reason: str = ""

    def describe(self) -> str:
        if self.type == "none":
            return "no automatic action"
        if self.type == "scale_deployment":
            return f"scale deployment {self.namespace}/{self.name} to {self.replicas} replicas"
        if self.type == "restart_deployment":
            return f"rollout-restart deployment {self.namespace}/{self.name}"
        return f"delete pod {self.namespace}/{self.name}"


class Analysis(BaseModel):
    summary: str
    root_cause: str
    confidence: float = 0.5
    actions: list[Action] = Field(default_factory=list)
    source: Literal["llm", "rules"] = "rules"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Incident(BaseModel):
    id: str
    alertname: str
    namespace: str = ""
    pod: str = ""
    deployment: str = ""
    severity: str = ""
    status: IncidentStatus = "analyzing"
    context: dict[str, Any] = Field(default_factory=dict)
    analysis: Analysis | None = None
    notes: list[str] = Field(default_factory=list)
    result: str | None = None
    created_at: str = Field(default_factory=_now)
    updated_at: str = Field(default_factory=_now)
