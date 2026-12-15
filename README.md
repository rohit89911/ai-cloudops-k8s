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

### Prerequisites

Required: Docker (rootful or rootless), [kind](https://kind.sigs.k8s.io/) 0.20+, `kubectl`, Helm 3,
Python 3.11+, `make`. ~8 GB free RAM for `make up`; add 6-8 GB more for `make up-ai`. Full details
and the WSL2-without-Docker-Desktop path are in [docs/install.md](docs/install.md).

| Need | Version | Check | Where to get it |
|---|---|---|---|
| Docker Engine (no Docker Desktop needed) | any recent | `docker info` | `scripts/wsl-setup.sh` on Ubuntu/WSL2, or your OS package |
| kind | 0.20+ | `kind version` | https://kind.sigs.k8s.io/ |
| kubectl | within 1 minor of the cluster | `kubectl version --client` | https://kubernetes.io/docs/tasks/tools/ |
| Helm | 3.x | `helm version` | https://helm.sh/docs/intro/install/ |
| Python + venv | 3.11+ | `python3 --version` | `apt install python3 python3-venv python3-pip` |
| make, git, curl | any | `make -v` | `apt install make git curl` |
| RAM | 8 GB free (`make up`), +6-8 GB (`make up-ai`) | `free -g` | WSL2: set `memory=` in `%UserProfile%\.wslconfig` |
| Free ports | 8080, 3000 | `ss -ltn` | stop whatever uses them, or delete old kind clusters |

No cloud account, API key or paid licence is needed. Check everything in one go:

```bash
make prereqs      # prints ok / warn / FAIL with the fix for each
```

A bare Ubuntu/WSL2 install is usually missing `make` and a plain `python` shim — fix both up front:

```bash
sudo apt-get update && sudo apt-get install -y make python-is-python3 python3-venv python3-pip
```

`make test` installs the agent with `pip install -e ".[dev]"`; on Debian/Ubuntu's system Python this
fails with `error: externally-managed-environment` unless you run it inside a venv:

```bash
cd agent && python3 -m venv .venv && .venv/bin/pip install -q -e ".[dev]" && .venv/bin/python -m pytest -q
```

**Running `kind` on WSL2 with rootless Docker:** cluster creation can fail with
`could not find a log line that matches "...Multi-User System..."`. This is almost always
`fs.inotify.max_user_instances` (Ubuntu's default is 128) run out by more than one or two nested
kind clusters. Fix:

```bash
sudo sysctl -w fs.inotify.max_user_instances=8192                       # takes effect immediately
echo "fs.inotify.max_user_instances=8192" | sudo tee -a /etc/sysctl.conf  # survives a reboot
kind get clusters                                                        # delete any clusters you don't need
```

### What each command installs

| Command | Creates | Pulls (approx.) | Typical time, cold cache |
|---|---|---|---|
| `make test` | a `venv` under `agent/.venv` | agent's pip dependencies (~small) | under 1 min |
| `make up` | `kind` cluster `cloudops` (control-plane + worker); namespaces `monitoring`, `cloudops`, `demo` | kind node image, kube-prometheus-stack + loki-stack charts, builds `cloudops-agent:dev` locally | 8-12 min |
| `make up-ai` | namespaces `ollama`, `k8sgpt-operator-system` | `ollama/ollama` image (~3.4 GB) + the `qwen2.5:7b` model (~4.7 GB) + k8sgpt-operator image | 5-10 min on a normal connection |
| `make up-security` | namespaces `kyverno`, `trivy-system`, `opencost`, `argocd` | Kyverno, Trivy operator, OpenCost, Argo CD charts | 3-6 min |
| `make demo` | 4 Deployments in `demo` | small (busybox/nginx images already local or tiny) | a few seconds to apply; alerts take 1-4 min to fire |

Nothing here talks to an external API or leaves the cluster other than pulling these public
images/charts — no account, token, or cloud resource is required.

### Steps

```bash
make prereqs             # check this machine first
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

### Open the UIs

| What | URL | Login |
|---|---|---|
| Agent dashboard (incidents, approve / reject) | http://localhost:8080 | approver token (below) |
| Grafana (metrics + Loki logs) | http://localhost:3000 | `admin` / `admin` (local demo only) |
| Prometheus | http://localhost:9090 | none; needs the port-forward below |
| Alertmanager | http://localhost:9093 | none; needs the port-forward below |

```bash
kubectl -n monitoring port-forward svc/kube-prometheus-stack-prometheus 9090
kubectl -n monitoring port-forward svc/kube-prometheus-stack-alertmanager 9093   # second terminal
```

Approver token (printed once by `make up`, and always in the cluster secret):

```bash
kubectl -n cloudops get secret cloudops-agent -o jsonpath='{.data.approver-token}' | base64 -d; echo
```

On WSL2, open the URLs in your Windows browser: WSL forwards `localhost`.

### What to verify locally

After `make up` and `make demo`, check the pipeline end to end rather than trusting that the
commands exited 0:

```bash
kubectl get pods -A | grep -v kube-system          # everything Running/Completed, no CrashLoopBackOff
curl -s http://localhost:8080/healthz              # {"status":"ok",...}
curl -s http://localhost:8080/incidents | python3 -m json.tool   # one incident per fired alert
```

Give alerts 1-4 minutes after `make demo` (each rule's `for:` window, plus Alertmanager's
`group_wait`) before expecting all four incidents — `badimage`/`crashloop` fire within ~1 min,
`pending` within ~2 min. Confirm `DRY_RUN` and the approval gate actually work before trusting them
on anything real: approve the `crashloop` incident's restart action with the printed token and watch
`kubectl -n demo get pods` for the restart, then confirm nothing applies without that token.

If you also ran `make up-ai`, confirm the agent is actually using the LLM and not silently falling
back:

```bash
curl -s http://localhost:8080/incidents | python3 -c "
import json,sys
for i in json.load(sys.stdin):
    print(i['analysis']['source'], i['alertname'], i.get('notes'))
"
```

`source: "llm"` with empty `notes` means Ollama answered; `source: "rules"` with a note like
`LLM unavailable, used rules: ...` means it fell back (check `kubectl -n ollama get pods` and that
`OLLAMA_URL`/`OLLAMA_MODEL` on the agent Deployment match the running Ollama service). CPU-only
inference of a 7B model is slow enough that some requests legitimately time out and fall back to
rules even when Ollama is healthy — that is the graceful-degradation design working, not a bug.

**Known gap:** `make up-ai`'s K8sGPT install currently fails to apply its CR —
`spec.ai.backend: Unsupported value: "ollama"` — because the installed K8sGPT operator/CRD version
doesn't support an `ollama` backend value. The operator pod itself comes up fine; only the in-cluster
K8sGPT scan (a feature separate from the alert-driven agent above) is affected. See
[docs/roadmap.md](docs/roadmap.md) (`up-ai` is "written against the public charts; not run in CI
yet").

### Clean up

```bash
make demo-down    # remove the four broken apps
make down         # delete the whole kind cluster (frees RAM and ports)
```

### Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `permission denied ... /var/run/docker.sock` | your user is not in the `docker` group yet. `sudo usermod -aG docker $USER`, then open a **new** terminal |
| `Cannot connect to the Docker daemon` | start it: `sudo systemctl start docker` (WSL2 needs systemd enabled in `/etc/wsl.conf`) |
| `kind create cluster` hangs or fails with the `Multi-User System` log line | inotify limit, see the fix above |
| `localhost:8080` refuses the connection | the cluster is not running on this machine: `kind get clusters`, `docker ps`, then `make up`. Nothing is hosted anywhere else. On WSL2 first run `curl http://localhost:8080/healthz` inside WSL; if that works but the Windows browser does not, the problem is WSL localhost forwarding, not the stack |
| Pods stuck `Pending` or the machine freezes | not enough RAM; run `make down`, close other apps, skip `make up-ai` |
| `make test` says `externally-managed-environment` | use `make test` (it uses `agent/.venv`) and not a bare `pip install` |
| No incidents after `make demo` | wait 1-4 minutes; then `kubectl -n cloudops logs deploy/cloudops-agent` and check Alertmanager routes to the agent |
| Approve returns 401 or 403 | wrong token, or the agent has no `APPROVER_TOKEN` |

More in [docs/operations.md](docs/operations.md).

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
