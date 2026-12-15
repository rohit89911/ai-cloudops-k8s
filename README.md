# AI-Powered CloudOps for Kubernetes

An open-source reference stack that watches a Kubernetes cluster, explains **why** something broke
using a **local, open-weights LLM**, and fixes it only through guardrails and a human approval.

Everything here is open source and runs on your laptop with `kind`. No SaaS, no API keys, no data
leaves the cluster.

```
 broken pod ──► Prometheus ──► Alertmanager ──webhook──► cloudops-agent
                    │                                      │ 1. collect evidence (pod state, events,
   Loki ◄── Promtail (logs)                                │    logs, Prometheus metrics, Loki logs)
                                                           │ 2. ask local LLM (Ollama) for root cause
                                                           │    └─ LLM down? deterministic rules instead
                                                           │ 3. guardrails drop any unsafe action
                                                           │ 4. human approves (token-protected)
                                                           ▼ 5. act (dry-run by default) + notify
                                                    Kubernetes API (namespace-scoped RBAC)
```

## Why it is built this way

- **The model proposes, it never decides.** LLM output must match a strict schema, every action is
  checked against guardrails (allowed namespaces, only the failing workload, bounded replicas), and
  anything beyond deleting one controller-managed pod needs human approval.
- **Dry-run is the default.** Turning on real changes is an explicit `DRY_RUN=false`.
- **Fixes that belong in Git stay in Git.** OOMKilled or a bad image tag produce a diagnosis and a
  recommended manifest change, not a live hot-fix.
- **It degrades gracefully.** No LLM or a failing LLM falls back to deterministic rules.
- **Least privilege.** Cluster-wide read-only; write access only through a `Role` in namespaces you opt in.

## What is in the box

| Layer | Tool | Licence |
|---|---|---|
| Local cluster | kind | Apache-2.0 |
| Metrics, alerting | Prometheus, Alertmanager (kube-prometheus-stack) | Apache-2.0 |
| Dashboards | Grafana | AGPL-3.0 |
| Logs | Loki, Promtail | AGPL-3.0 |
| LLM runtime | Ollama | MIT |
| Default model | Qwen2.5 7B (swap freely; check each model's licence) | Apache-2.0 |
| In-cluster AI scans | K8sGPT operator | Apache-2.0 |
| **AI agent (this repo)** | FastAPI, Pydantic, httpx, kubernetes client | MIT / BSD / Apache-2.0 |
| Policy | Kyverno | Apache-2.0 |
| Vulnerabilities | Trivy operator | Apache-2.0 |
| Cost | OpenCost | Apache-2.0 |
| GitOps | Argo CD | Apache-2.0 |
| This project | | Apache-2.0 |

Licences are listed from each project's published terms; confirm them before redistributing.

## Quick start (local)

Requirements: Docker, [kind](https://kind.sigs.k8s.io/), kubectl, Helm, ~8 GB free RAM
(more if you also run the LLM). Details in [docs/install.md](docs/install.md).

```bash
make test                # 27 agent tests, no cluster needed
make up                  # kind + Prometheus + Alertmanager + Grafana + Loki + agent
make up-ai               # optional: Ollama (local LLM) + K8sGPT. Without it the agent uses rules.
make demo                # deploy 4 deliberately broken apps
open http://localhost:8080   # incidents dashboard (approve/reject with the printed token)
open http://localhost:3000   # Grafana (admin / admin)
make down
```

The four demo apps and what the agent concludes:

| App | Failure | Diagnosis | Proposed action |
|---|---|---|---|
| `crashloop` | container exits 1 | crash loop, see logs | restart deployment (needs approval) |
| `oom` | exceeds 32Mi limit | OOMKilled | none: raise limit in Git |
| `badimage` | tag does not exist | ImagePullBackOff | none: fix the image in Git |
| `pending` | requests 64 CPU | cannot be scheduled | none: lower requests or add capacity |

## Configuration

All settings are environment variables on the agent. See [docs/configuration.md](docs/configuration.md).
Key ones: `DRY_RUN` (default `true`), `AUTO_REMEDIATE` (default `false`), `ALLOWED_NAMESPACES`
(default `demo`), `APPROVER_TOKEN`, `OLLAMA_URL`, `OLLAMA_MODEL`, `NOTIFY_WEBHOOK_URL`.

## Docs

- [Architecture](docs/architecture.md)
- [Install and run](docs/install.md)
- [Configuration](docs/configuration.md)
- [Security and safety model](docs/security.md)
- [Operations runbook](docs/operations.md)
- [Roadmap and known limits](docs/roadmap.md)

## Status

Early reference implementation (v0.1). The agent logic is covered by unit tests and linted in CI.
CI also brings up the core stack on kind, deploys the four broken demo apps and checks the agent's
incidents. See [docs/roadmap.md](docs/roadmap.md) for what has and has not been validated.

## License

Apache-2.0. See [LICENSE](LICENSE). Contributions welcome: [CONTRIBUTING.md](CONTRIBUTING.md).
