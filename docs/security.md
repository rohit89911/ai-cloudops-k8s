# Security and safety model

## Threat: a wrong or manipulated model

Logs are attacker-influenced text that reaches the prompt (prompt injection). The design assumes the
model can be wrong or hostile:

- Output is parsed against a fixed schema; unknown action types are rejected.
- Actions are validated by code, not by the model: same namespace as the incident, namespace
  allow-listed and not `kube-system`/`kube-public`/`kube-node-lease`, target must be the failing pod or
  its owning deployment, replicas bounded.
- Only `restart_deployment`, `scale_deployment` and `delete_pod` exist in the executor.
- Anything except deleting one pod needs a human. Auto-remediation is off by default.
- Dry-run is on by default.

## Threat: over-privileged agent

- Cluster-wide permissions are read-only (`ClusterRole cloudops-agent-read`).
- Write permissions are a namespaced `Role` you add per allow-listed namespace. Without the Role the
  Kubernetes API refuses the call even if a guardrail bug let it through.
- The pod runs as non-root with a read-only root filesystem and no capabilities.

## Threat: unauthorised approval

- Approve/reject require `X-Approver-Token` and are disabled when no token is set. The token is
  compared in constant time. For production, put the agent behind your SSO proxy and replace the
  shared token with per-user identity.
- The webhook has no auth; restrict it with the included `NetworkPolicy` and cluster network rules.
  The local demo also opens the port through a NodePort. Remove that for real clusters.

## Data handling

Prompts contain pod status, events and log tails. With Ollama they stay inside the cluster. If you
point `OLLAMA_URL` at a remote service you are sending that data out.

## Reporting a vulnerability

See [SECURITY.md](../SECURITY.md).

## Known gaps

- Incident history is in memory only and there is no audit log beyond the incident notes and logs.
- The shared approver token is a minimum, not a finished identity story.
- Secrets that appear in logs are not redacted before prompting yet.
