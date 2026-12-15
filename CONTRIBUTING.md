# Contributing

Thanks for helping. This project aims to stay small, safe and 100% open source.

## Ground rules

- **Open source only.** New components must have an OSI-approved licence. Please avoid
  source-available licences (BSL, SSPL, Elastic) and proprietary SaaS dependencies. Note the licence in
  the README table.
- **Safety first.** Changes to `remediation.py` or `service.py` need tests showing the guardrails
  still hold. A new action type must be added to the executor, the schema, the guardrails and the tests together.
- **No secrets** in the repo, issues or logs.

## Develop

```bash
cd agent
python -m venv .venv && . .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && pytest -q
```

## Pull requests

Small, focused PRs with a short description of what and why. CI (ruff, pytest, yamllint, image build)
must pass. If you changed manifests or Helm values, say how you tested them.
