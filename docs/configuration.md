# Configuration

All settings are environment variables read by `cloudops_agent.config.Settings`.

| Variable | Default | Meaning |
|---|---|---|
| `PROMETHEUS_URL` | empty | Prometheus base URL. Empty disables metrics evidence. |
| `LOKI_URL` | empty | Loki base URL. Empty disables Loki log evidence. |
| `OLLAMA_URL` | empty | Ollama base URL. Empty means rules only, no LLM. |
| `OLLAMA_MODEL` | `qwen2.5:7b` | Model tag served by Ollama. |
| `LLM_TIMEOUT_S` | `90` | LLM call timeout in seconds. |
| `DRY_RUN` | `true` | When true, approved actions are only logged. |
| `AUTO_REMEDIATE` | `false` | Run low-risk actions without approval (needs `DRY_RUN=false`). |
| `ALLOWED_NAMESPACES` | `demo` | Comma list. Actions outside it are dropped. |
| `MAX_REPLICAS` | `10` | Upper bound for `scale_deployment`. |
| `APPROVER_TOKEN` | empty | Shared secret for approve/reject. Empty disables approvals. |
| `NOTIFY_WEBHOOK_URL` | empty | Incoming webhook (Mattermost, Rocket.Chat, Slack-compatible). |
| `LOG_TAIL_LINES` | `50` | Log lines collected per pod. |

## API

| Method and path | Auth | Purpose |
|---|---|---|
| `POST /webhook/alertmanager` | none (cluster network policy) | Alertmanager webhook receiver |
| `GET /incidents`, `GET /incidents/{id}` | none | Read incidents |
| `POST /incidents/{id}/approve` | `X-Approver-Token` | Approve proposed actions |
| `POST /incidents/{id}/reject` | `X-Approver-Token` | Reject |
| `GET /healthz`, `GET /metrics` | none | Health, Prometheus metrics |

## Actions the agent can ever take

`restart_deployment`, `scale_deployment` (1 to `MAX_REPLICAS`), `delete_pod`. Nothing else exists
in the executor, whatever the model says.
