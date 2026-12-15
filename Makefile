.PHONY: test lint up up-ai up-security up-all demo demo-down down

test:        ## run the agent tests
	cd agent && python -m pip install -q -e ".[dev]" && python -m pytest -q

lint:        ## lint the agent
	cd agent && python -m ruff check .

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
