#!/usr/bin/env bash
# Install the local toolchain inside Ubuntu on WSL2 (or any Ubuntu/Debian) WITHOUT Docker Desktop:
# Docker Engine (Ubuntu's docker.io package), kind, kubectl and Helm. All are open source.
# Needs sudo. Run once, then open a NEW terminal so the docker group applies.
set -euo pipefail

if [ "$(id -u)" -eq 0 ]; then
  echo "Run as your normal user (the script calls sudo where needed)."; exit 1
fi

echo "==> Docker Engine"
sudo apt-get update -y
sudo apt-get install -y docker.io curl ca-certificates git make python3
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

echo "==> kubectl"
KVER="$(curl -fsSL https://dl.k8s.io/release/stable.txt)"
curl -fsSLo /tmp/kubectl "https://dl.k8s.io/release/${KVER}/bin/linux/amd64/kubectl"
sudo install -m 0755 /tmp/kubectl /usr/local/bin/kubectl

echo "==> kind"
curl -fsSLo /tmp/kind https://kind.sigs.k8s.io/dl/latest/kind-linux-amd64
sudo install -m 0755 /tmp/kind /usr/local/bin/kind

echo "==> Helm"
curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | sudo bash

echo
echo "Installed: $(docker --version | cut -d, -f1) | $(kind version | cut -d' ' -f1-2) | kubectl ${KVER} | $(helm version --short)"
echo "Now close this terminal, open a new one, and run:  make up && make demo"
