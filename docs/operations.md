# Operations runbook

## What each alert means and the usual fix

| Alert | Typical cause | Agent proposes | Real fix |
|---|---|---|---|
| `PodCrashLooping` | bad config, missing dependency, bug | rollout restart (approval) | read the logs; fix config or code in Git |
| `PodOOMKilled` | memory limit too low or a leak | nothing | raise the limit or fix the leak in Git |
| `PodImagePullFailing` | wrong tag, private registry without secret | nothing | fix image or `imagePullSecret` in Git |
| `PodStuckPending` | requests too large, taints, no capacity | nothing | lower requests, add nodes, fix selectors |

## Reading an incident

`GET /incidents/<id>` returns the evidence (`context`), the `analysis` (cause, confidence, `source` of
`llm` or `rules`), proposed `actions`, and `notes`. Notes say if the LLM was unavailable or an action
was dropped by a guardrail and why.

## Metrics to watch

- `cloudops_incidents_total{status}`: outcomes.
- `cloudops_llm_failures_total`: LLM fell back to rules. A rising value means Ollama is unhealthy.
- `cloudops_actions_total{type,outcome}`: includes `rejected_by_guardrail`.

## Common problems

- **No incidents appear.** Check Alertmanager routes to `cloudops-agent` and that
  `kubectl -n cloudops logs deploy/cloudops-agent` shows webhook requests.
- **Always `source: rules`.** `OLLAMA_URL` is empty or Ollama has not finished pulling the model
  (`kubectl -n ollama logs deploy/ollama`).
- **Approve returns 403.** `APPROVER_TOKEN` is not set on the agent.
- **Action fails with Forbidden.** The namespace has no remediation `Role`. That is the RBAC working.
