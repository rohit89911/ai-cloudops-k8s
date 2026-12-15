"""Evidence collectors: Kubernetes API, Prometheus and Loki.

Everything here is read-only. Each collector is small and replaceable so tests can
swap in fakes and so other backends can be added without touching the rest.
"""

from __future__ import annotations

import re
import time
from typing import Any, Protocol

import httpx

from .config import Settings


class ClusterReader(Protocol):
    def pod_snapshot(self, namespace: str, pod: str) -> dict[str, Any]: ...
    def pod_events(self, namespace: str, pod: str) -> list[str]: ...
    def pod_logs(self, namespace: str, pod: str, tail: int) -> str: ...
    def owner_deployment(self, namespace: str, pod: str) -> str: ...


def _container_state(status: Any) -> dict[str, Any]:
    state: dict[str, Any] = {
        "name": status.name,
        "ready": status.ready,
        "restart_count": status.restart_count,
    }
    current = status.state
    if current and current.waiting:
        state["waiting_reason"] = current.waiting.reason
        state["waiting_message"] = (current.waiting.message or "")[:300]
    if current and current.terminated:
        state["terminated_reason"] = current.terminated.reason
        state["exit_code"] = current.terminated.exit_code
    last = status.last_state
    if last and last.terminated:
        state["last_terminated_reason"] = last.terminated.reason
        state["last_exit_code"] = last.terminated.exit_code
    return state


class KubeReader:
    """Reads pod state through the official Kubernetes Python client."""

    def __init__(self) -> None:
        self._core: Any = None

    def _api(self) -> Any:
        if self._core is None:
            from kubernetes import client, config

            try:
                config.load_incluster_config()
            except config.ConfigException:
                config.load_kube_config()
            self._core = client.CoreV1Api()
        return self._core

    def pod_snapshot(self, namespace: str, pod: str) -> dict[str, Any]:
        obj = self._api().read_namespaced_pod(pod, namespace)
        conditions = {c.type: c.status for c in (obj.status.conditions or [])}
        return {
            "phase": obj.status.phase,
            "node": obj.spec.node_name,
            "conditions": conditions,
            "containers": [_container_state(s) for s in (obj.status.container_statuses or [])],
            "resources": {
                c.name: {
                    "requests": (c.resources.requests or {}) if c.resources else {},
                    "limits": (c.resources.limits or {}) if c.resources else {},
                }
                for c in obj.spec.containers
            },
        }

    def pod_events(self, namespace: str, pod: str) -> list[str]:
        events = self._api().list_namespaced_event(
            namespace, field_selector=f"involvedObject.name={pod}"
        )
        items = sorted(events.items, key=lambda e: e.last_timestamp or e.event_time or 0)
        return [f"{e.type} {e.reason}: {(e.message or '')[:240]}" for e in items[-10:]]

    def pod_logs(self, namespace: str, pod: str, tail: int) -> str:
        api = self._api()
        try:
            return api.read_namespaced_pod_log(pod, namespace, tail_lines=tail, previous=True)
        except Exception:
            return api.read_namespaced_pod_log(pod, namespace, tail_lines=tail)

    def owner_deployment(self, namespace: str, pod: str) -> str:
        obj = self._api().read_namespaced_pod(pod, namespace)
        for ref in obj.metadata.owner_references or []:
            if ref.kind == "ReplicaSet":
                # ReplicaSet names are "<deployment>-<pod-template-hash>".
                return re.sub(r"-[a-z0-9]{5,10}$", "", ref.name)
        return ""


class PrometheusClient:
    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self._base = base_url
        self._timeout = timeout

    def instant(self, query: str) -> float | None:
        if not self._base:
            return None
        resp = httpx.get(f"{self._base}/api/v1/query", params={"query": query}, timeout=self._timeout)
        resp.raise_for_status()
        result = resp.json().get("data", {}).get("result", [])
        return float(result[0]["value"][1]) if result else None

    def pod_metrics(self, namespace: str, pod: str) -> dict[str, float | None]:
        sel = f'namespace="{namespace}",pod="{pod}",container!=""'
        return {
            "memory_working_set_bytes": self.instant(
                f"sum(container_memory_working_set_bytes{{{sel}}})"
            ),
            "cpu_cores_5m": self.instant(
                f"sum(rate(container_cpu_usage_seconds_total{{{sel}}}[5m]))"
            ),
            "restarts_1h": self.instant(
                f'sum(increase(kube_pod_container_status_restarts_total{{namespace="{namespace}",'
                f'pod="{pod}"}}[1h]))'
            ),
        }


class LokiClient:
    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self._base = base_url
        self._timeout = timeout

    def pod_logs(self, namespace: str, pod: str, limit: int) -> list[str]:
        if not self._base:
            return []
        now = time.time_ns()
        params = {
            "query": f'{{namespace="{namespace}",pod="{pod}"}}',
            "start": str(now - 15 * 60 * 1_000_000_000),
            "end": str(now),
            "limit": str(limit),
            "direction": "backward",
        }
        resp = httpx.get(f"{self._base}/loki/api/v1/query_range", params=params, timeout=self._timeout)
        resp.raise_for_status()
        lines: list[str] = []
        for stream in resp.json().get("data", {}).get("result", []):
            lines.extend(v[1] for v in stream.get("values", []))
        return lines[:limit]


def build_context(
    labels: dict[str, str],
    reader: ClusterReader,
    prom: PrometheusClient | None,
    loki: LokiClient | None,
    settings: Settings,
) -> dict[str, Any]:
    """Gather evidence for one alert. A failing source is recorded, never fatal."""
    namespace = labels.get("namespace", "")
    pod = labels.get("pod", "")
    ctx: dict[str, Any] = {"alert_labels": labels, "errors": []}
    if not (namespace and pod):
        ctx["errors"].append("alert has no namespace/pod label; nothing to collect")
        return ctx

    def attempt(name: str, fn: Any) -> Any:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - evidence is best effort
            ctx["errors"].append(f"{name}: {type(exc).__name__}: {str(exc)[:160]}")
            return None

    ctx["snapshot"] = attempt("pod_snapshot", lambda: reader.pod_snapshot(namespace, pod))
    ctx["events"] = attempt("pod_events", lambda: reader.pod_events(namespace, pod)) or []
    logs = attempt("pod_logs", lambda: reader.pod_logs(namespace, pod, settings.log_tail_lines))
    ctx["logs"] = (logs or "")[-3000:]
    ctx["deployment"] = attempt("owner", lambda: reader.owner_deployment(namespace, pod)) or ""
    if prom:
        ctx["metrics"] = attempt("prometheus", lambda: prom.pod_metrics(namespace, pod))
    if loki:
        ctx["loki_logs"] = attempt("loki", lambda: loki.pod_logs(namespace, pod, 30)) or []
    return ctx
