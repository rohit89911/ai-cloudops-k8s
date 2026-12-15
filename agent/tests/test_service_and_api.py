from __future__ import annotations

from fastapi.testclient import TestClient

from cloudops_agent.config import Settings
from cloudops_agent.main import create_app
from cloudops_agent.models import Action, Alert, Analysis

from .conftest import CRASH, OOM, FakeAnalyzer

FIRING = Alert(labels={"alertname": "PodCrashLooping", "namespace": "demo", "pod": "web-abc"})


def test_crashloop_waits_for_approval_then_dry_runs(make_service):
    svc, executor = make_service()  # dry_run defaults to True
    inc = svc.handle_alert(FIRING)
    assert inc.status == "awaiting_approval"
    assert inc.analysis.source == "rules"
    svc.approve(inc.id, "alice")
    assert inc.status == "dry_run" and "DRY RUN" in inc.result
    assert executor.calls == []  # nothing touched the cluster


def test_real_run_executes_after_approval(make_service):
    svc, executor = make_service(settings=Settings(dry_run=False, allowed_namespaces=("demo",)))
    inc = svc.handle_alert(FIRING)
    svc.approve(inc.id, "alice")
    assert inc.status == "executed"
    assert [a.type for a in executor.calls] == ["restart_deployment"]


def test_oom_needs_no_approval_and_no_action(make_service):
    svc, executor = make_service(containers=OOM)
    inc = svc.handle_alert(Alert(labels={**FIRING.labels, "alertname": "PodOOMKilled"}))
    assert inc.status == "no_action" and executor.calls == []


def test_reject(make_service):
    svc, executor = make_service()
    inc = svc.handle_alert(FIRING)
    svc.reject(inc.id, "bob")
    assert inc.status == "rejected" and executor.calls == []


def test_cannot_approve_twice(make_service):
    svc, _ = make_service()
    inc = svc.handle_alert(FIRING)
    svc.approve(inc.id, "alice")
    try:
        svc.approve(inc.id, "alice")
    except ValueError:
        return
    raise AssertionError("second approval should fail")


def test_duplicate_alert_reuses_open_incident(make_service):
    svc, _ = make_service()
    first = svc.handle_alert(FIRING)
    assert svc.handle_alert(FIRING).id == first.id
    assert len(svc.list()) == 1


def test_resolved_alert_closes_open_incident(make_service):
    svc, _ = make_service()
    inc = svc.handle_alert(FIRING)
    svc.handle_alert(Alert(status="resolved", labels=FIRING.labels))
    assert inc.status == "resolved"


def test_llm_failure_falls_back_to_rules(make_service):
    svc, _ = make_service(analyzer=FakeAnalyzer(error=RuntimeError("ollama down")))
    inc = svc.handle_alert(FIRING)
    assert inc.analysis.source == "rules"
    assert any("LLM unavailable" in n for n in inc.notes)


def test_llm_action_outside_guardrails_is_dropped(make_service):
    evil = Analysis(
        summary="s",
        root_cause="c",
        source="llm",
        actions=[Action(type="delete_pod", namespace="kube-system", name="coredns")],
    )
    svc, executor = make_service(analyzer=FakeAnalyzer(result=evil))
    inc = svc.handle_alert(FIRING)
    assert inc.status == "no_action" and executor.calls == []
    assert any("dropped proposed action" in n for n in inc.notes)


def test_auto_remediation_only_for_low_risk(make_service):
    low = Analysis(
        summary="s", root_cause="c", source="llm",
        actions=[Action(type="delete_pod", namespace="demo", name="web-abc")],
    )
    settings = Settings(dry_run=False, auto_remediate=True, allowed_namespaces=("demo",))
    svc, executor = make_service(settings=settings, analyzer=FakeAnalyzer(result=low))
    inc = svc.handle_alert(FIRING)
    assert inc.status == "executed" and len(executor.calls) == 1

    svc2, executor2 = make_service(settings=settings)  # rules propose a restart: medium risk
    inc2 = svc2.handle_alert(FIRING)
    assert inc2.status == "awaiting_approval" and executor2.calls == []


def test_api_webhook_and_token_protected_approval(make_service):
    svc, _ = make_service(containers=CRASH)
    client = TestClient(create_app(svc))
    body = {"alerts": [{"status": "firing", "labels": FIRING.labels}]}
    assert client.post("/webhook/alertmanager", json=body).status_code == 202
    incidents = client.get("/incidents").json()
    assert len(incidents) == 1 and incidents[0]["status"] == "awaiting_approval"
    iid = incidents[0]["id"]

    assert client.post(f"/incidents/{iid}/approve").status_code == 401
    assert client.post(f"/incidents/{iid}/approve", headers={"X-Approver-Token": "bad"}).status_code == 401
    ok = client.post(f"/incidents/{iid}/approve", headers={"X-Approver-Token": "t"})
    assert ok.status_code == 200 and ok.json()["status"] == "dry_run"
    assert client.post(f"/incidents/{iid}/approve", headers={"X-Approver-Token": "t"}).status_code == 409


def test_api_approvals_disabled_without_token(make_service):
    svc, _ = make_service(settings=Settings(approver_token=""))
    client = TestClient(create_app(svc))
    assert client.post("/incidents/x/approve").status_code == 403


def test_health_and_metrics(make_service):
    svc, _ = make_service()
    client = TestClient(create_app(svc))
    assert client.get("/healthz").json()["status"] == "ok"
    assert "cloudops_incidents_total" in client.get("/metrics").text
