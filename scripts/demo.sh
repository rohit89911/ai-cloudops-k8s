#!/usr/bin/env bash
# Break things on purpose and watch the agent react.
# Usage: scripts/demo.sh up|status|down
set -euo pipefail
cd "$(dirname "$0")/.."

case "${1:-up}" in
  up)
    kubectl apply -f deploy/demo/broken-apps.yaml
    echo "Applied 4 broken apps. Alerts fire after 1-2 minutes. Open http://localhost:8080"
    ;;
  status)
    kubectl -n demo get pods
    curl -s http://localhost:8080/incidents | python -m json.tool | head -60
    ;;
  down)
    kubectl delete -f deploy/demo/broken-apps.yaml --ignore-not-found
    ;;
  *) echo "usage: $0 up|status|down"; exit 2 ;;
esac
