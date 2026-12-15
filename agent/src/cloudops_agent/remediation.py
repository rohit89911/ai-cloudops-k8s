"""Guardrails and executors for remediation actions.

Principle: the model proposes, the guardrails decide what is even allowed, and a human
approves anything beyond the lowest-risk action. Nothing here trusts model output.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Protocol

from .config import Settings
from .models import Action, Incident

PROTECTED_NAMESPACES = frozenset({"kube-system", "kube-public", "kube-node-lease"})
# Deleting one pod managed by a controller is the only action allowed without approval.
LOW_RISK = frozenset({"delete_pod"})


def validate(action: Action, incident: Incident, settings: Settings) -> str | None:
    """Return None if the action is allowed, otherwise the reason it was rejected."""
    if action.type == "none":
        return None
    if action.namespace != incident.namespace:
        return f"namespace {action.namespace!r} is not the incident namespace"
    if action.namespace in PROTECTED_NAMESPACES:
        return f"namespace {action.namespace!r} is protected"
    if action.namespace not in settings.allowed_namespaces:
        return f"namespace {action.namespace!r} is not in ALLOWED_NAMESPACES"
    if action.type in {"restart_deployment", "scale_deployment"}:
        if not incident.deployment or action.name != incident.deployment:
            return f"{action.name!r} is not the deployment that owns the failing pod"
    if action.type == "delete_pod" and action.name != incident.pod:
        return f"{action.name!r} is not the failing pod"
    if action.type == "scale_deployment":
        if action.replicas is None or not 1 <= action.replicas <= settings.max_replicas:
            return f"replicas must be between 1 and {settings.max_replicas}"
    return None


def is_low_risk(actions: list[Action]) -> bool:
    real = [a for a in actions if a.type != "none"]
    return bool(real) and all(a.type in LOW_RISK for a in real)


class Executor(Protocol):
    def execute(self, action: Action) -> str: ...


class KubeExecutor:
    """Applies an already-validated action through the Kubernetes API."""

    def __init__(self) -> None:
        self._apps: Any = None
        self._core: Any = None

    def _clients(self) -> tuple[Any, Any]:
        if self._apps is None:
            from kubernetes import client, config

            try:
                config.load_incluster_config()
            except config.ConfigException:
                config.load_kube_config()
            self._apps = client.AppsV1Api()
            self._core = client.CoreV1Api()
        return self._apps, self._core

    def execute(self, action: Action) -> str:
        apps, core = self._clients()
        if action.type == "restart_deployment":
            stamp = datetime.now(UTC).isoformat(timespec="seconds")
            patch = {
                "spec": {
                    "template": {
                        "metadata": {"annotations": {"kubectl.kubernetes.io/restartedAt": stamp}}
                    }
                }
            }
            apps.patch_namespaced_deployment(action.name, action.namespace, patch)
            return f"restarted deployment {action.namespace}/{action.name}"
        if action.type == "scale_deployment":
            patch = {"spec": {"replicas": action.replicas}}
            apps.patch_namespaced_deployment_scale(action.name, action.namespace, patch)
            return f"scaled {action.namespace}/{action.name} to {action.replicas}"
        if action.type == "delete_pod":
            core.delete_namespaced_pod(action.name, action.namespace)
            return f"deleted pod {action.namespace}/{action.name}"
        return "nothing to do"
