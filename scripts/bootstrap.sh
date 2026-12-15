#!/usr/bin/env bash
# Stand up the whole stack on a local kind cluster. Every component is open source.
# Usage: scripts/bootstrap.sh [core|ai|security|all]     (default: core)
set -euo pipefail
cd "$(dirname "$0")/.."

STAGE="${1:-core}"
CLUSTER=cloudops

need() { command -v "$1" >/dev/null || { echo "missing required tool: $1 (see docs/install.md)"; exit 1; }; }
for t in docker kind kubectl helm; do need "$t"; done

repo() { helm repo add "$1" "$2" >/dev/null 2>&1 || true; }

cluster() {
  kind get clusters | grep -qx "$CLUSTER" || kind create cluster --config deploy/kind/kind-config.yaml
  kubectl config use-context "kind-$CLUSTER" >/dev/null
}

observability() {
  repo prometheus-community https://prometheus-community.github.io/helm-charts
  repo grafana https://grafana.github.io/helm-charts
  helm repo update >/dev/null
  helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
    -n monitoring --create-namespace -f deploy/helm/kube-prometheus-stack.yaml --wait --timeout 10m
  helm upgrade --install loki grafana/loki-stack \
    -n monitoring -f deploy/helm/loki-stack.yaml --wait --timeout 10m
  kubectl apply -f deploy/manifests/alert-rules.yaml
}

agent() {
  docker build -t cloudops-agent:dev agent
  kind load docker-image cloudops-agent:dev --name "$CLUSTER"
  kubectl apply -f deploy/manifests/agent.yaml
  if ! kubectl -n cloudops get secret cloudops-agent >/dev/null 2>&1; then
    TOKEN="$(head -c 24 /dev/urandom | base64 | tr -d '/+=' | head -c 24)"
    kubectl -n cloudops create secret generic cloudops-agent --from-literal=approver-token="$TOKEN"
    echo "Approver token (shown once, also in the cluster secret): $TOKEN"
  fi
  kubectl -n cloudops rollout restart deploy/cloudops-agent
  kubectl -n cloudops rollout status deploy/cloudops-agent --timeout=120s
}

ai() {
  repo otwld https://otwld.github.io/ollama-helm/
  repo k8sgpt https://charts.k8sgpt.ai
  helm repo update >/dev/null
  helm upgrade --install ollama otwld/ollama -n ollama --create-namespace \
    -f deploy/helm/ollama.yaml --wait --timeout 20m
  helm upgrade --install k8sgpt-operator k8sgpt/k8sgpt-operator \
    -n k8sgpt-operator-system --create-namespace -f deploy/helm/k8sgpt-operator.yaml --wait
  kubectl apply -f deploy/manifests/k8sgpt.yaml || echo "K8sGPT CR not applied; check the CRD version."
}

security() {
  repo kyverno https://kyverno.github.io/kyverno/
  repo aqua https://aquasecurity.github.io/helm-charts/
  repo falcosecurity https://falcosecurity.github.io/charts
  repo opencost https://opencost.github.io/opencost-helm-chart
  repo argo https://argoproj.github.io/argo-helm
  helm repo update >/dev/null
  helm upgrade --install kyverno kyverno/kyverno -n kyverno --create-namespace --wait
  kubectl apply -f deploy/policies/kyverno-baseline.yaml
  helm upgrade --install trivy-operator aqua/trivy-operator -n trivy-system --create-namespace
  helm upgrade --install opencost opencost/opencost -n opencost --create-namespace \
    -f deploy/helm/security-and-cost.yaml || true
  helm upgrade --install argocd argo/argo-cd -n argocd --create-namespace
  echo "Falco needs kernel/eBPF support; install it separately on a real node pool: see docs/install.md"
}

case "$STAGE" in
  core)     cluster; observability; agent ;;
  ai)       cluster; ai ;;
  security) cluster; security ;;
  all)      cluster; observability; ai; agent; security ;;
  *) echo "unknown stage: $STAGE"; exit 2 ;;
esac

echo
echo "Done ($STAGE). Dashboard: http://localhost:8080   Grafana: http://localhost:3000 (admin/admin)"
