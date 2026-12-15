# Roadmap and known limits

## Validation status (be honest about what is proven)

| Area | Status |
|---|---|
| Agent logic: rules, guardrails, approval flow, API, LLM parsing | 27 unit tests, ruff clean, run in CI |
| Dockerfile | built in CI |
| YAML manifests | linted with yamllint in CI; the agent, alert-rule and demo manifests are also applied by the e2e job |
| Core stack on kind: `bootstrap.sh core` (kube-prometheus-stack, Loki, agent), alert rules, the four demo failures, approval in dry-run | **run end to end in CI** (`e2e-kind` workflow, rules-only mode, about 9 minutes) |
| Optional stack: Ollama, K8sGPT, Kyverno, Trivy, OpenCost, Argo CD, `make up-ai` / `up-security` | written against the public charts; **not run in CI yet** |
| Ollama + qwen2.5:7b answer quality | not yet measured on the demo failures (CI runs without the LLM) |

If you run the demo and something needs fixing, please open an issue or a PR.

## Next

1. Extend the kind CI run to the LLM path (a small model) and to the optional security stack.
2. Persist incidents (SQLite or PostgreSQL) and add an audit log.
3. Redact secrets from logs before prompting.
4. Per-user approvals via OIDC (Keycloak, Dex) instead of a shared token.
5. GitOps remediation: open a pull request with the manifest fix (memory limit, image tag) instead
   of only describing it, with Argo CD rolling it out.
6. More signals: node pressure, HPA saturation, PVC full, Kyverno and Trivy findings as context.
7. Evaluation harness: replay recorded failures against several local models and score diagnoses.
8. OpenTelemetry traces for each incident.
9. Helm chart for the agent.
