# Install and run

## Requirements

- Docker (or Podman with the kind provider), [kind](https://kind.sigs.k8s.io/), `kubectl`, `helm` 3
- Bash (Linux, macOS, WSL or Git Bash on Windows)
- Python 3.11+ to run the tests
- RAM: about 6 GB for `make up`; add 8 GB or more for the 7B model in `make up-ai`.
  On a small machine use a smaller model in `deploy/helm/ollama.yaml` and `OLLAMA_MODEL`.

## Windows without Docker Desktop

Docker Desktop is not required. Use WSL2 with Ubuntu and Docker Engine (open source):

```bash
# inside Ubuntu on WSL2 (systemd enabled)
git clone https://github.com/rohit89911/ai-cloudops-k8s && cd ai-cloudops-k8s
bash scripts/wsl-setup.sh      # docker.io, kind, kubectl, helm; asks for your sudo password
# open a NEW terminal, then:
make up && make demo
```

Open http://localhost:8080 and http://localhost:3000 in your Windows browser; WSL2 forwards
localhost. Check your organisation's policy before installing Docker Engine on a managed machine.

## Steps

```bash
make test            # no cluster needed
make up              # core stack
make up-ai           # optional local LLM
make demo            # broken apps
```

`make up` prints the approver token once. It is also stored in the secret
`cloudops/cloudops-agent`:

```bash
kubectl -n cloudops get secret cloudops-agent -o jsonpath='{.data.approver-token}' | base64 -d
```

Open the dashboard at http://localhost:8080 and approve or reject incidents. The same actions work
through the API:

```bash
curl -X POST -H "X-Approver-Token: $TOKEN" http://localhost:8080/incidents/<id>/approve
```

## Turn on real changes

The agent starts in dry-run. After you have watched several dry runs:

```bash
kubectl -n cloudops set env deploy/cloudops-agent DRY_RUN=false
```

Only the `demo` namespace has write RBAC and is allow-listed by default.

## Chart versions

`scripts/bootstrap.sh` installs charts without pinning versions so the repo does not carry stale
numbers. For anything beyond a demo, pin each `helm upgrade --install` with `--version`.

## Falco

Falco needs eBPF or a kernel module and often does not run inside kind on Docker Desktop. Install
it on a real node pool with the `falcosecurity/falco` chart and `deploy/helm/security-and-cost.yaml`
as a starting point.

## Remove everything

```bash
make down
```
