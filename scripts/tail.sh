#!/usr/bin/env bash
set -euo pipefail

CONTAINER="${OMEGACLAW_CONTAINER:-${1:-omegaclaw}}"
exec docker logs -f "${CONTAINER}"
