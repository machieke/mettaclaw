#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
IMAGE="${OMEGACLAW_IMAGE:-mettaclaw:secure}"

docker build -t "${IMAGE}" "${REPO_ROOT}"
