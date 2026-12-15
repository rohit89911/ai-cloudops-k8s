"""Runtime settings, read from environment variables."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _csv(value: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    if not value:
        return default
    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    prometheus_url: str = ""
    loki_url: str = ""
    ollama_url: str = ""
    ollama_model: str = "qwen2.5:7b"
    llm_timeout_s: float = 90.0
    # Safety: nothing is changed in the cluster unless dry_run is turned off explicitly.
    dry_run: bool = True
    # Safety: even with dry_run off, only low-risk actions may run without a human.
    auto_remediate: bool = False
    allowed_namespaces: tuple[str, ...] = ("demo",)
    max_replicas: int = 10
    # Approve/reject endpoints are disabled until a token is configured.
    approver_token: str = ""
    notify_webhook_url: str = ""
    log_tail_lines: int = 50

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        e = os.environ if env is None else env
        return cls(
            prometheus_url=e.get("PROMETHEUS_URL", "").rstrip("/"),
            loki_url=e.get("LOKI_URL", "").rstrip("/"),
            ollama_url=e.get("OLLAMA_URL", "").rstrip("/"),
            ollama_model=e.get("OLLAMA_MODEL", cls.ollama_model),
            llm_timeout_s=float(e.get("LLM_TIMEOUT_S", cls.llm_timeout_s)),
            dry_run=_bool(e.get("DRY_RUN"), True),
            auto_remediate=_bool(e.get("AUTO_REMEDIATE"), False),
            allowed_namespaces=_csv(e.get("ALLOWED_NAMESPACES"), ("demo",)),
            max_replicas=int(e.get("MAX_REPLICAS", cls.max_replicas)),
            approver_token=e.get("APPROVER_TOKEN", ""),
            notify_webhook_url=e.get("NOTIFY_WEBHOOK_URL", ""),
            log_tail_lines=int(e.get("LOG_TAIL_LINES", cls.log_tail_lines)),
        )
