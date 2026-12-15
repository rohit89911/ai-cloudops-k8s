#!/usr/bin/env bash
# Check that this machine can run the stack. Usage: scripts/check-prereqs.sh   (or: make prereqs)
# Exits non-zero if a REQUIRED check fails. Warnings do not fail the run.
set -uo pipefail

fail=0
ok()   { printf '  ok    %s\n' "$1"; }
bad()  { printf '  FAIL  %s\n        fix: %s\n' "$1" "$2"; fail=1; }
warn() { printf '  warn  %s\n        %s\n' "$1" "$2"; }

echo "Required tools"
for t in docker kind kubectl helm make git curl; do
  if command -v "$t" >/dev/null; then ok "$t ($(command -v "$t"))"
  else bad "$t not found" "see docs/install.md (WSL2: bash scripts/wsl-setup.sh). If it lives in ~/.local/bin, put that directory on your PATH"; fi
done

if command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  ok "python3 $(python3 -c 'import platform; print(platform.python_version())') (>= 3.11)"
else
  bad "python3 >= 3.11 not found" "sudo apt-get install -y python3 python3-venv python3-pip"
fi
python3 -c 'import venv' 2>/dev/null || bad "python3-venv missing" "sudo apt-get install -y python3-venv"

echo "Docker"
if command -v docker >/dev/null; then
  if docker info >/dev/null 2>&1; then ok "docker daemon reachable"
  else bad "docker daemon not reachable" "start it (sudo systemctl start docker) and make sure your user is in the docker group; open a NEW terminal after usermod -aG docker \$USER"; fi
fi

echo "Resources"
mem_gb=$(awk '/MemTotal/ {printf "%d", $2/1024/1024}' /proc/meminfo 2>/dev/null || echo 0)
if [ "${mem_gb:-0}" -ge 8 ]; then ok "${mem_gb} GB RAM visible (core stack needs about 6-8 GB)"
else bad "only ${mem_gb} GB RAM visible" "need about 8 GB for make up; WSL2: raise memory in %UserProfile%\\.wslconfig"; fi
[ "${mem_gb:-0}" -ge 16 ] || warn "make up-ai (local LLM) needs 6-8 GB more" "use a smaller model or skip up-ai"

inotify=$(cat /proc/sys/fs/inotify/max_user_instances 2>/dev/null || echo 0)
if [ "$inotify" -ge 512 ]; then ok "fs.inotify.max_user_instances=$inotify"
else warn "fs.inotify.max_user_instances=$inotify" "kind may fail to start; run: sudo sysctl -w fs.inotify.max_user_instances=8192"; fi

echo "Ports"
for p in 8080 3000; do
  if (ss -ltn 2>/dev/null || netstat -ltn 2>/dev/null) | grep -q ":$p "; then
    warn "port $p already in use" "kind publishes the dashboard on 8080 and Grafana on 3000; free the port or an old cluster may be using it (kind get clusters)"
  else ok "port $p free"; fi
done

echo
if [ "$fail" -eq 0 ]; then echo "All required checks passed. Next: make up"; else echo "Fix the FAIL items above, then re-run."; fi
exit "$fail"
