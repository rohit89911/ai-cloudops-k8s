from __future__ import annotations

from cloudops_agent import rules
from cloudops_agent.config import Settings
from cloudops_agent.models import Action, Incident
from cloudops_agent.remediation import is_low_risk, validate

S = Settings(allowed_namespaces=("demo",), max_replicas=5)
INC = Incident(id="1", alertname="PodCrashLooping", namespace="demo", pod="web-abc", deployment="web")


def ctx(containers, phase="Running", events=None):
    return {"snapshot": {"phase": phase, "containers": containers}, "events": events or []}


def test_oom_proposes_no_hot_fix():
    a = rules.analyze("X", "demo", "web-abc", "web", ctx([{"last_terminated_reason": "OOMKilled"}]))
    assert "memory" in a.root_cause.lower()
    assert [x.type for x in a.actions] == ["none"]


def test_image_pull_proposes_no_action():
    a = rules.analyze("X", "demo", "p", "web", ctx([{"waiting_reason": "ImagePullBackOff"}]))
    assert [x.type for x in a.actions] == ["none"]


def test_pending_is_detected_from_events():
    pending = ctx([], phase="Pending", events=["Warning FailedScheduling: 0/1"])
    a = rules.analyze("X", "demo", "p", "web", pending)
    assert "scheduled" in a.summary


def test_crashloop_proposes_restart():
    a = rules.analyze("PodCrashLooping", "demo", "p", "web", ctx([{"waiting_reason": "CrashLoopBackOff"}]))
    assert a.actions[0].type == "restart_deployment" and a.actions[0].name == "web"


def test_unknown_pattern_is_low_confidence():
    a = rules.analyze("Odd", "demo", "p", "web", ctx([]))
    assert a.confidence < 0.3 and not a.actions


def test_guardrail_allows_matching_restart():
    assert validate(Action(type="restart_deployment", namespace="demo", name="web"), INC, S) is None


def test_guardrail_blocks_other_namespace_and_protected():
    other = Action(type="restart_deployment", namespace="prod", name="web")
    assert "not the incident namespace" in validate(other, INC, S)
    inc = INC.model_copy(update={"namespace": "kube-system"})
    kube = Action(type="delete_pod", namespace="kube-system", name="web-abc")
    assert "protected" in validate(kube, inc, S)


def test_guardrail_blocks_namespace_outside_allowlist():
    inc = INC.model_copy(update={"namespace": "payments"})
    act = Action(type="delete_pod", namespace="payments", name="web-abc")
    assert "ALLOWED_NAMESPACES" in validate(act, inc, S)


def test_guardrail_blocks_invented_names():
    assert validate(Action(type="restart_deployment", namespace="demo", name="db"), INC, S)
    assert validate(Action(type="delete_pod", namespace="demo", name="other"), INC, S)


def test_guardrail_bounds_replicas():
    ok = Action(type="scale_deployment", namespace="demo", name="web", replicas=3)
    assert validate(ok, INC, S) is None
    for n in (0, 6, None):
        bad = Action(type="scale_deployment", namespace="demo", name="web", replicas=n)
        assert validate(bad, INC, S)


def test_low_risk_only_for_delete_pod():
    assert is_low_risk([Action(type="delete_pod", namespace="demo", name="p")])
    assert not is_low_risk([Action(type="restart_deployment", namespace="demo", name="web")])
    assert not is_low_risk([Action(type="none")])
