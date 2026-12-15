from __future__ import annotations

import json

import httpx
import pytest

from cloudops_agent.llm import OllamaAnalyzer


def _mock(content: str, monkeypatch) -> None:
    def fake_post(url, json=None, timeout=None):  # noqa: A002
        assert url.endswith("/api/chat") and json["format"]["type"] == "object"
        return httpx.Response(200, json={"message": {"content": content}}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)


def test_valid_llm_answer_is_parsed(monkeypatch):
    answer = {
        "summary": "s", "root_cause": "bad config", "confidence": 7,
        "actions": [{"type": "restart_deployment", "namespace": "demo", "name": "web", "reason": "r"}],
    }
    _mock(json.dumps(answer), monkeypatch)
    out = OllamaAnalyzer("http://o", "m", 5).analyze("A", "demo", "p", "web", {})
    assert out.source == "llm" and out.confidence == 1.0  # clamped
    assert out.actions[0].type == "restart_deployment"


def test_invalid_json_raises(monkeypatch):
    _mock("not json", monkeypatch)
    with pytest.raises(ValueError):
        OllamaAnalyzer("http://o", "m", 5).analyze("A", "demo", "p", "web", {})


def test_unknown_action_type_is_rejected(monkeypatch):
    bad = {"summary": "s", "root_cause": "c", "confidence": 0.5, "actions": [{"type": "rm_rf"}]}
    _mock(json.dumps(bad), monkeypatch)
    with pytest.raises(ValueError):
        OllamaAnalyzer("http://o", "m", 5).analyze("A", "demo", "p", "web", {})
