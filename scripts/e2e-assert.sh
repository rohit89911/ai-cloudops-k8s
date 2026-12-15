#!/usr/bin/env bash
# Wait for the demo failures to turn into incidents and check what the agent concluded.
# Runs against the kind cluster from `make up` + `make demo`. Rules mode (no LLM) is assumed.
set -euo pipefail

URL="${AGENT_URL:-http://localhost:8080}"
TIMEOUT="${E2E_TIMEOUT:-900}"
TOKEN="${APPROVER_TOKEN:-$(kubectl -n cloudops get secret cloudops-agent -o jsonpath='{.data.approver-token}' | base64 -d)}"

check() {
  python3 - "$URL" <<'PY'
import json, sys, urllib.request

incidents = json.load(urllib.request.urlopen(sys.argv[1] + "/incidents"))
demo = [i for i in incidents if i["namespace"] == "demo"]
errors = []


def find(app, predicate):
    return [i for i in demo if i["pod"].startswith(app + "-") and i.get("analysis") and predicate(i)]


def text(i):
    a = i["analysis"]
    return (a["summary"] + " " + a["root_cause"]).lower()


checks = {
    "crashloop proposes a restart awaiting approval": find(
        "crashloop",
        lambda i: i["status"] == "awaiting_approval"
        and any(a["type"] == "restart_deployment" for a in i["analysis"]["actions"]),
    ),
    "oom is diagnosed as memory": find("oom", lambda i: "memory" in text(i)),
    "badimage is diagnosed as image pull": find("badimage", lambda i: "pull" in text(i)),
    "pending is diagnosed as unschedulable": find("pending", lambda i: "pending" in text(i) or "schedul" in text(i)),
}
for name, found in checks.items():
    print(("ok   " if found else "wait ") + name)
    if not found:
        errors.append(name)
sys.exit(1 if errors else 0)
PY
}

deadline=$((SECONDS + TIMEOUT))
until check; do
  if [ "$SECONDS" -ge "$deadline" ]; then
    echo "timed out after ${TIMEOUT}s waiting for incidents"
    exit 1
  fi
  sleep 15
done

echo "--- approving the crashloop incident (dry run expected)"
ID=$(python3 - "$URL" <<'PY'
import json, sys, urllib.request
for i in json.load(urllib.request.urlopen(sys.argv[1] + "/incidents")):
    if i["namespace"] == "demo" and i["pod"].startswith("crashloop-") and i["status"] == "awaiting_approval":
        print(i["id"]); break
PY
)
test -n "$ID"
STATUS=$(curl -fsS -X POST -H "X-Approver-Token: $TOKEN" "$URL/incidents/$ID/approve" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')
echo "status after approval: $STATUS"
test "$STATUS" = "dry_run"
echo "E2E OK"
