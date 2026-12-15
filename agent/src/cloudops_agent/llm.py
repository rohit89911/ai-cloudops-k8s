"""Root-cause analysis with a local, open-source LLM served by Ollama.

The model is only allowed to *propose*. Its output is validated against a strict schema
and every proposed action then passes the guardrails in remediation.py.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
from pydantic import ValidationError

from .models import Analysis

SYSTEM_PROMPT = """You are a careful Kubernetes site reliability engineer.
You receive evidence about one alert: pod status, events, recent logs and metrics.
Reply with ONE JSON object and nothing else, with these keys:
  summary: one sentence
  root_cause: the most likely cause, grounded in the evidence
  confidence: number from 0 to 1
  actions: list of objects {type, namespace, name, replicas, reason}
Allowed action types: restart_deployment, scale_deployment, delete_pod, none.
Rules:
- Use only the namespace, deployment and pod given in the evidence. Never invent names.
- If the fix needs a manifest change (memory limit, image tag, config), use type "none"
  and say what to change in reason. Do not try to hot-fix it.
- Prefer no action over a risky action. If evidence is thin, say so and lower confidence.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "root_cause": {"type": "string"},
        "confidence": {"type": "number"},
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["restart_deployment", "scale_deployment", "delete_pod", "none"],
                    },
                    "namespace": {"type": "string"},
                    "name": {"type": "string"},
                    "replicas": {"type": ["integer", "null"]},
                    "reason": {"type": "string"},
                },
                "required": ["type"],
            },
        },
    },
    "required": ["summary", "root_cause", "confidence", "actions"],
}


def build_prompt(alertname: str, namespace: str, pod: str, deployment: str, ctx: dict[str, Any]) -> str:
    evidence = {
        "alert": alertname,
        "namespace": namespace,
        "pod": pod,
        "deployment": deployment,
        "snapshot": ctx.get("snapshot"),
        "events": ctx.get("events"),
        "metrics": ctx.get("metrics"),
        "recent_logs": ctx.get("logs"),
        "loki_logs": ctx.get("loki_logs"),
    }
    return json.dumps(evidence, default=str)[:8000]


class OllamaAnalyzer:
    def __init__(self, base_url: str, model: str, timeout: float) -> None:
        self._base = base_url
        self._model = model
        self._timeout = timeout

    def analyze(
        self, alertname: str, namespace: str, pod: str, deployment: str, ctx: dict[str, Any]
    ) -> Analysis:
        """Return an Analysis, or raise. The caller falls back to rules on any error."""
        body = {
            "model": self._model,
            "stream": False,
            "format": SCHEMA,
            "options": {"temperature": 0.1},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_prompt(alertname, namespace, pod, deployment, ctx)},
            ],
        }
        resp = httpx.post(f"{self._base}/api/chat", json=body, timeout=self._timeout)
        resp.raise_for_status()
        content = resp.json()["message"]["content"]
        try:
            data = json.loads(content)
            data["source"] = "llm"
            data["confidence"] = max(0.0, min(1.0, float(data.get("confidence", 0.5))))
            return Analysis.model_validate(data)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            raise ValueError(f"LLM returned an invalid analysis: {exc}") from exc
