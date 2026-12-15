# cloudops-agent

The AI agent of the [ai-cloudops-k8s](../README.md) project.

It receives Alertmanager webhooks, collects evidence (pod state, events, logs, Prometheus
metrics, Loki logs), asks a local open-source LLM (Ollama) for a root cause and a proposed fix,
and runs the fix only if it passes guardrails and a human approves it. If the LLM is down it
falls back to deterministic rules, so it never goes blind.

See the repository README and `docs/` for architecture, safety model and configuration.
