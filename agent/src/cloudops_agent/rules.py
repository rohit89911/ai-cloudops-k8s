"""Deterministic fallback analysis.

Used when no LLM is configured or the LLM fails. It also acts as a baseline the LLM
answer can be compared against. Rules only ever propose low-impact actions, and for
problems that need a manifest change (memory limit, bad image) they propose none, because
those fixes belong in Git, not in a live cluster edit.
"""

from __future__ import annotations

from typing import Any

from .models import Action, Analysis


def _reasons(snapshot: dict[str, Any] | None) -> set[str]:
    reasons: set[str] = set()
    for c in (snapshot or {}).get("containers", []):
        for key in ("waiting_reason", "terminated_reason", "last_terminated_reason"):
            if c.get(key):
                reasons.add(str(c[key]))
    return reasons


def analyze(alertname: str, namespace: str, pod: str, deployment: str, ctx: dict[str, Any]) -> Analysis:
    snapshot = ctx.get("snapshot")
    reasons = _reasons(snapshot)
    events = " ".join(ctx.get("events", []))

    if "OOMKilled" in reasons:
        return Analysis(
            summary=f"{pod} was killed for exceeding its memory limit.",
            root_cause="Container memory use exceeded its limit (OOMKilled). Restarting will not fix it.",
            confidence=0.9,
            source="rules",
            actions=[
                Action(
                    type="none",
                    namespace=namespace,
                    name=deployment or pod,
                    reason="Raise the memory limit or fix the leak in Git, then let GitOps roll it out.",
                )
            ],
        )

    if reasons & {"ImagePullBackOff", "ErrImagePull"}:
        return Analysis(
            summary=f"{pod} cannot pull its image.",
            root_cause="Image name or tag is wrong, or the registry credentials are missing.",
            confidence=0.85,
            source="rules",
            actions=[
                Action(
                    type="none",
                    namespace=namespace,
                    name=deployment or pod,
                    reason="Fix the image reference or imagePullSecret in Git.",
                )
            ],
        )

    if "FailedScheduling" in events or (snapshot or {}).get("phase") == "Pending":
        return Analysis(
            summary=f"{pod} is Pending and cannot be scheduled.",
            root_cause="No node satisfies the pod's resource requests, selectors or taints.",
            confidence=0.7,
            source="rules",
            actions=[
                Action(
                    type="none",
                    namespace=namespace,
                    name=deployment or pod,
                    reason="Lower the requests, add node capacity, or fix selectors/tolerations.",
                )
            ],
        )

    if "CrashLoopBackOff" in reasons or alertname == "PodCrashLooping":
        actions = []
        if deployment:
            actions.append(
                Action(
                    type="restart_deployment",
                    namespace=namespace,
                    name=deployment,
                    reason="A restart clears transient failures; if it loops again, inspect the logs.",
                )
            )
        return Analysis(
            summary=f"{pod} is crash looping.",
            root_cause="The container exits repeatedly. Check the last logs for the failing step.",
            confidence=0.5,
            source="rules",
            actions=actions,
        )

    return Analysis(
        summary=f"Alert {alertname} fired for {pod or 'a workload'}; no known pattern matched.",
        root_cause="Not determined from the collected evidence.",
        confidence=0.2,
        source="rules",
        actions=[],
    )
