"""Incident lifecycle: alert -> evidence -> analysis -> guardrails -> approval -> action."""

from __future__ import annotations

import logging
import threading
import uuid
from datetime import UTC, datetime
from typing import Any

from prometheus_client import Counter

from . import rules
from .collectors import ClusterReader, LokiClient, PrometheusClient, build_context
from .config import Settings
from .llm import OllamaAnalyzer
from .models import Alert, Analysis, Incident
from .notify import Notifier
from .remediation import Executor, is_low_risk, validate

log = logging.getLogger(__name__)

INCIDENTS = Counter("cloudops_incidents_total", "Incidents by final state", ["status"])
LLM_FAILURES = Counter("cloudops_llm_failures_total", "LLM analyses that fell back to rules")
ACTIONS = Counter("cloudops_actions_total", "Remediation actions", ["type", "outcome"])

OPEN = {"analyzing", "awaiting_approval"}


class IncidentService:
    def __init__(
        self,
        settings: Settings,
        reader: ClusterReader,
        executor: Executor,
        notifier: Notifier,
        analyzer: OllamaAnalyzer | None = None,
        prom: PrometheusClient | None = None,
        loki: LokiClient | None = None,
    ) -> None:
        self.settings = settings
        self._reader = reader
        self._executor = executor
        self._notifier = notifier
        self._analyzer = analyzer
        self._prom = prom
        self._loki = loki
        self._incidents: dict[str, Incident] = {}
        self._lock = threading.Lock()

    # ----- queries -----
    def list(self) -> list[Incident]:
        with self._lock:
            return sorted(self._incidents.values(), key=lambda i: i.created_at, reverse=True)

    def get(self, incident_id: str) -> Incident | None:
        with self._lock:
            return self._incidents.get(incident_id)

    # ----- alert intake -----
    def handle_alert(self, alert: Alert) -> Incident | None:
        labels = alert.labels
        key = (labels.get("alertname", ""), labels.get("namespace", ""), labels.get("pod", ""))
        if alert.status == "resolved":
            return self._resolve(key)
        with self._lock:
            for existing in self._incidents.values():
                if existing.status in OPEN and (
                    existing.alertname, existing.namespace, existing.pod
                ) == key:
                    return existing  # already being handled
            incident = Incident(
                id=uuid.uuid4().hex[:10],
                alertname=key[0],
                namespace=key[1],
                pod=key[2],
                severity=labels.get("severity", ""),
            )
            self._incidents[incident.id] = incident
        self._investigate(incident)
        return incident

    def _resolve(self, key: tuple[str, str, str]) -> Incident | None:
        with self._lock:
            for inc in self._incidents.values():
                if inc.status in OPEN and (inc.alertname, inc.namespace, inc.pod) == key:
                    inc.status = "resolved"
                    inc.notes.append("alert resolved before any action was taken")
                    INCIDENTS.labels("resolved").inc()
                    return inc
        return None

    def _investigate(self, incident: Incident) -> None:
        ctx = build_context(
            {"alertname": incident.alertname, "namespace": incident.namespace, "pod": incident.pod},
            self._reader,
            self._prom,
            self._loki,
            self.settings,
        )
        incident.context = ctx
        incident.deployment = ctx.get("deployment", "")
        analysis = self._analyze(incident, ctx)

        kept = []
        for action in analysis.actions:
            problem = validate(action, incident, self.settings)
            if problem:
                incident.notes.append(f"dropped proposed action ({action.type}): {problem}")
                ACTIONS.labels(action.type, "rejected_by_guardrail").inc()
            else:
                kept.append(action)
        analysis.actions = kept
        incident.analysis = analysis

        real = [a for a in kept if a.type != "none"]
        if not real:
            self._finish(incident, "no_action", "no automatic action proposed")
        elif self.settings.auto_remediate and not self.settings.dry_run and is_low_risk(real):
            incident.notes.append("auto-remediation: all actions are low risk")
            self._run(incident, approver="auto")
        else:
            incident.status = "awaiting_approval"
            self._notify(incident)

    def _analyze(self, incident: Incident, ctx: dict[str, Any]) -> Analysis:
        args = (incident.alertname, incident.namespace, incident.pod, incident.deployment, ctx)
        if self._analyzer:
            try:
                return self._analyzer.analyze(*args)
            except Exception as exc:  # noqa: BLE001 - never block on the model
                LLM_FAILURES.inc()
                incident.notes.append(f"LLM unavailable, used rules: {type(exc).__name__}")
                log.warning("LLM analysis failed: %s", exc)
        return rules.analyze(*args)

    # ----- human decisions -----
    def approve(self, incident_id: str, approver: str) -> Incident:
        inc = self._require(incident_id)
        if inc.status != "awaiting_approval":
            raise ValueError(f"incident is {inc.status}, not awaiting approval")
        self._run(inc, approver)
        return inc

    def reject(self, incident_id: str, approver: str) -> Incident:
        inc = self._require(incident_id)
        if inc.status != "awaiting_approval":
            raise ValueError(f"incident is {inc.status}, not awaiting approval")
        inc.notes.append(f"rejected by {approver}")
        self._finish(inc, "rejected", "rejected by a human")
        return inc

    def _require(self, incident_id: str) -> Incident:
        inc = self.get(incident_id)
        if inc is None:
            raise KeyError(incident_id)
        return inc

    def _run(self, incident: Incident, approver: str) -> None:
        actions = [a for a in (incident.analysis.actions if incident.analysis else []) if a.type != "none"]
        incident.notes.append(f"approved by {approver}")
        if self.settings.dry_run:
            lines = [f"DRY RUN, would {a.describe()}" for a in actions]
            for a in actions:
                ACTIONS.labels(a.type, "dry_run").inc()
            self._finish(incident, "dry_run", "; ".join(lines))
            return
        results: list[str] = []
        try:
            for a in actions:
                results.append(self._executor.execute(a))
                ACTIONS.labels(a.type, "executed").inc()
        except Exception as exc:  # noqa: BLE001
            ACTIONS.labels("any", "failed").inc()
            self._finish(incident, "failed", f"{'; '.join(results)} | error: {exc}")
            return
        self._finish(incident, "executed", "; ".join(results))

    def _finish(self, incident: Incident, status: str, result: str) -> None:
        incident.status = status  # type: ignore[assignment]
        incident.result = result
        incident.updated_at = datetime.now(UTC).isoformat(timespec="seconds")
        INCIDENTS.labels(status).inc()
        self._notify(incident)

    def _notify(self, incident: Incident) -> None:
        a = incident.analysis
        text = (
            f"[{incident.status}] {incident.alertname} {incident.namespace}/{incident.pod} "
            f"(incident {incident.id})"
        )
        if a:
            text += f"\nCause: {a.root_cause}"
            for act in a.actions:
                text += f"\nProposed: {act.describe()}"
        if incident.result:
            text += f"\nResult: {incident.result}"
        self._notifier.send(text)
