# Architecture

## Flow

1. **Detect.** Prometheus evaluates the rules in `deploy/manifests/alert-rules.yaml`
   (`PodCrashLooping`, `PodOOMKilled`, `PodImagePullFailing`, `PodStuckPending`).
2. **Route.** Alertmanager groups alerts and POSTs them to the agent at
   `/webhook/alertmanager` (resolved notifications included).
3. **Collect.** For each alert the agent reads, read-only: pod status and container states,
   recent events, the last log lines (previous container if it restarted), Prometheus metrics for the
   pod, and Loki logs. A source that fails is recorded in `context.errors`; it never aborts the run.
4. **Analyse.** If `OLLAMA_URL` is set the agent asks the local model for a JSON answer constrained by
   a schema. On any error or invalid output it falls back to `rules.py`.
5. **Guard.** `remediation.validate` drops every proposed action that is not safe: wrong namespace,
   protected namespace, namespace not allow-listed, a workload other than the failing one, or replica
   counts out of bounds.
6. **Decide.** No real action: incident closes as `no_action`. Only low-risk actions with
   `AUTO_REMEDIATE=true` and `DRY_RUN=false`: executes automatically. Otherwise it waits in
   `awaiting_approval`.
7. **Act and tell.** After approval the agent runs the action (or logs a dry run) and posts the result
   to `NOTIFY_WEBHOOK_URL`.

## Components

| File | Role |
|---|---|
| `main.py` | FastAPI app: webhook, incidents, approve/reject, `/healthz`, `/metrics`, dashboard |
| `service.py` | Incident lifecycle, de-duplication, approval and auto-remediation policy |
| `collectors.py` | Kubernetes, Prometheus and Loki readers behind small interfaces |
| `llm.py` | Ollama client with strict JSON schema and output validation |
| `rules.py` | Deterministic fallback diagnosis |
| `remediation.py` | Guardrails and the Kubernetes executor |
| `notify.py` | Generic incoming-webhook notifier |

## Why Ollama and a local model

Cluster logs and events can contain secrets and customer data. A local model keeps them in the
cluster. The model sits behind one HTTP call, so another OpenAI-compatible open-source server
(vLLM, llama.cpp server, LocalAI) can replace it with a small change in `llm.py`.

## Complementary tools

K8sGPT runs scheduled scans of the whole cluster and writes results as custom resources. The agent
is alert-driven and acts on one workload. They answer different questions and share the same model.

## State

Incidents are kept in memory. A restart loses history (open alerts re-fire and are re-analysed).
Persisting to PostgreSQL or SQLite is on the roadmap.
