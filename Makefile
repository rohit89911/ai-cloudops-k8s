.PHONY: prereqs test lint up up-ai up-security up-all demo demo-down down

prereqs:     ## check this machine can run the stack
	bash scripts/check-prereqs.sh

test:        ## run the agent tests in agent/.venv (works on Debian/Ubuntu system Python)
	cd agent && python3 -m venv .venv && .venv/bin/pip install -q -e ".[dev]" && .venv/bin/python -m pytest -q

lint:        ## lint the agent
	cd agent && python3 -m venv .venv && .venv/bin/pip install -q -e ".[dev]" && .venv/bin/python -m ruff check .

up:          ## kind + Prometheus/Alertmanager/Grafana + Loki + agent
	bash scripts/bootstrap.sh core

up-ai:       ## Ollama (local LLM) + K8sGPT operator
	bash scripts/bootstrap.sh ai

up-security: ## Kyverno, Trivy operator, OpenCost, Argo CD
	bash scripts/bootstrap.sh security

up-all:
	bash scripts/bootstrap.sh all

demo:        ## deploy four broken apps
	bash scripts/demo.sh up

demo-down:
	bash scripts/demo.sh down

down:        ## delete the kind cluster
	bash scripts/teardown.sh
