# Roadmap and known limits

## Validation status (be honest about what is proven)

| Area | Status |
|---|---|
| Agent logic: rules, guardrails, approval flow, API, LLM parsing | 27 unit tests, ruff clean, run in CI |
| Dockerfile | built in CI |
| YAML manifests | linted with yamllint in CI; not applied to a live cluster by CI |
| Helm values, `bootstrap.sh`, kind demo | written against the public charts; **not yet run end to end**. Expect small fixes (chart value names change between versions) |
| Ollama + qwen2.5:7b answer quality | not yet measured on the demo failures |

If you run the demo and something needs fixing, please open an issue or a PR.

## Next

1. Run the full demo on kind in CI (kind-action) and assert the four incidents appear.
2. Persist incidents (SQLite or PostgreSQL) and add an audit log.
3. Redact secrets from logs before prompting.
4. Per-user approvals via OIDC (Keycloak, Dex) instead of a shared token.
5. GitOps remediation: open a pull request with the manifest fix (memory limit, image tag) instead
   of only describing it, with Argo CD rolling it out.
6. More signals: node pressure, HPA saturation, PVC full, Kyverno and Trivy findings as context.
7. Evaluation harness: replay recorded failures against several local models and score diagnoses.
8. OpenTelemetry traces for each incident.
9. Helm chart for the agent.
