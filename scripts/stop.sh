#!/usr/bin/env bash
set -euo pipefail

CONTAINER="${OMEGACLAW_CONTAINER:-${1:-omegaclaw}}"
REMOVE_AFTER_STOP="${STOP_CLAW_REMOVE:-0}"

if ! docker ps -a --format '{{.Names}}' | grep -Fxq "${CONTAINER}"; then
  echo "Container '${CONTAINER}' was not found."
  exit 0
fi

docker stop "${CONTAINER}" >/dev/null
echo "Stopped ${CONTAINER}."

if [[ "${REMOVE_AFTER_STOP}" == "1" ]]; then
  docker rm "${CONTAINER}" >/dev/null
  echo "Removed ${CONTAINER}."
fi
