from __future__ import annotations

from typing import Any

import pytest

from cloudops_agent.config import Settings
from cloudops_agent.models import Action
from cloudops_agent.notify import Notifier
from cloudops_agent.service import IncidentService


class FakeReader:
    def __init__(self, containers: list[dict[str, Any]], phase: str = "Running", events=None):
        self._snapshot = {"phase": phase, "containers": containers, "conditions": {}}
        self._events = events or []

    def pod_snapshot(self, namespace: str, pod: str) -> dict[str, Any]:
        return self._snapshot

    def pod_events(self, namespace: str, pod: str) -> list[str]:
        return self._events

    def pod_logs(self, namespace: str, pod: str, tail: int) -> str:
        return "boom"

    def owner_deployment(self, namespace: str, pod: str) -> str:
        return "web"


class FakeExecutor:
    def __init__(self) -> None:
        self.calls: list[Action] = []

    def execute(self, action: Action) -> str:
        self.calls.append(action)
        return f"did {action.type}"


class FakeAnalyzer:
    def __init__(self, result=None, error: Exception | None = None):
        self._result, self._error = result, error

    def analyze(self, *args: Any):
        if self._error:
            raise self._error
        return self._result


CRASH = [{"name": "app", "ready": False, "restart_count": 5, "waiting_reason": "CrashLoopBackOff"}]
OOM = [{"name": "app", "ready": False, "restart_count": 3, "last_terminated_reason": "OOMKilled"}]


@pytest.fixture
def make_service():
    def _make(containers=CRASH, settings: Settings | None = None, analyzer=None, **kw):
        executor = FakeExecutor()
        svc = IncidentService(
            settings=settings or Settings(allowed_namespaces=("demo",), approver_token="t"),
            reader=FakeReader(containers, **kw),
            executor=executor,
            notifier=Notifier(""),
            analyzer=analyzer,
        )
        return svc, executor

    return _make
