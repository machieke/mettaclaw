#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
SCRIPT_NAME="$(basename "${BASH_SOURCE[0]}")"
AUTO_LOAD_ENV="${METTACLAW_AUTO_LOAD_ENV:-1}"
ENV_FILE="${METTACLAW_ENV_FILE:-${ROOT_DIR}/.env}"

if [[ "${AUTO_LOAD_ENV}" == "1" && -f "${ENV_FILE}" ]]; then
  while IFS= read -r raw_line || [[ -n "${raw_line}" ]]; do
    line="${raw_line#"${raw_line%%[![:space:]]*}"}"
    if [[ -z "${line}" || "${line:0:1}" == "#" ]]; then
      continue
    fi
    if [[ "${line}" == export\ * ]]; then
      line="${line#export }"
    fi
    if [[ "${line}" != *=* ]]; then
      continue
    fi
    key="${line%%=*}"
    value="${line#*=}"
    key="${key#"${key%%[![:space:]]*}"}"
    key="${key%"${key##*[![:space:]]}"}"
    if [[ ! "${key}" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
      continue
    fi
    if [[ -n "${!key+x}" ]]; then
      continue
    fi
    if [[ "${value}" == \"*\" && "${value}" == *\" ]]; then
      value="${value:1:${#value}-2}"
    elif [[ "${value}" == \'*\' && "${value}" == *\' ]]; then
      value="${value:1:${#value}-2}"
    fi
    export "${key}=${value}"
  done < "${ENV_FILE}"
fi

IMAGE="${OMEGACLAW_IMAGE:-mettaclaw:secure}"
CONTAINER="${OMEGACLAW_CONTAINER:-omegaclaw}"
CHANNEL_INPUT="${1:-${METTACLAW_IRC_CHANNEL:-${IRC_CHANNEL:-default}}}"
if [[ "${CHANNEL_INPUT}" == \#* ]]; then
  CHANNEL="${CHANNEL_INPUT}"
else
  CHANNEL="#${CHANNEL_INPUT}"
fi
AUTH_REQUIRED="${METTACLAW_AUTH_REQUIRED:-true}"
AUTH_SECRET="${METTACLAW_AUTH_SECRET:-}"
DRY_RUN="${START_CLAW_DRY_RUN:-0}"
MOUNT_CODEX_AUTH="${OMEGACLAW_MOUNT_CODEX_AUTH:-1}"
CODEX_AUTH_MOUNT_MODE="${OMEGACLAW_CODEX_AUTH_MOUNT_MODE:-rw}"
PROVIDER="${METTACLAW_PROVIDER:-}"
OPENAI_KEY="${OPENAI_API_KEY:-}"
IRC_USER_BASE="${IRC_USER:-maxbotnick}"
IRC_SERVER_VALUE="${IRC_SERVER:-${METTACLAW_IRC_SERVER:-irc.libera.chat}}"
IRC_PORT_VALUE="${IRC_PORT:-${METTACLAW_IRC_PORT:-6667}}"

if [[ -z "${PROVIDER}" ]]; then
  if [[ -n "${ASI_API_KEY:-}" && -z "${OPENAI_KEY}" ]]; then
    PROVIDER="ASICloud"
  else
    PROVIDER="OpenAI"
  fi
fi

if [[ "${PROVIDER,,}" == "codex" ]]; then
  echo "METTACLAW_PROVIDER=codex is no longer supported in-container; using OpenAI instead." >&2
  PROVIDER="OpenAI"
fi

if [[ "${PROVIDER,,}" == "openai" && -z "${OPENAI_KEY}" ]]; then
  echo "OPENAI_API_KEY is required when provider is OpenAI." >&2
  echo "Example: OPENAI_API_KEY='sk-...' METTACLAW_PROVIDER=OpenAI ${SCRIPT_DIR}/${SCRIPT_NAME} irc" >&2
  exit 1
fi

if [[ -z "${OPENAI_KEY}" ]]; then
  OPENAI_KEY="dummy-key-not-for-production"
fi

generate_secret() {
  python3 - <<'PY'
import secrets
print(secrets.token_hex(12))
PY
}

if [[ -z "${AUTH_SECRET}" && "${AUTH_REQUIRED}" == "true" ]]; then
  AUTH_SECRET="$(generate_secret)"
fi

MEMORY_DIR="${ROOT_DIR}/memory"
mkdir -p "${MEMORY_DIR}"

docker rm -f "${CONTAINER}" >/dev/null 2>&1 || true

DOCKER_ARGS=(
  run -d -it
  --name "${CONTAINER}"
  --init
  --security-opt no-new-privileges:true
  -v "${ROOT_DIR}:/PeTTa/repos/mettaclaw"
  -v "${MEMORY_DIR}:/PeTTa/repos/mettaclaw/memory"
  -e "METTACLAW_AUTH_REQUIRED=${AUTH_REQUIRED}"
  -e "METTACLAW_PROVIDER=${PROVIDER}"
  -e "METTACLAW_REASONING_MODE=${METTACLAW_REASONING_MODE:-medium}"
  -e "PYTHONPATH=/PeTTa/repos/mettaclaw/src"
  -e "OPENAI_API_KEY=${OPENAI_KEY}"
  -e "ASI_API_KEY=${ASI_API_KEY:-}"
  -e "IRC_CHANNEL=${CHANNEL}"
  -e "IRC_SERVER=${IRC_SERVER_VALUE}"
  -e "IRC_PORT=${IRC_PORT_VALUE}"
  -e "IRC_USER=${IRC_USER_BASE}"
)

if [[ -n "${AUTH_SECRET}" ]]; then
  DOCKER_ARGS+=(-e "METTACLAW_AUTH_SECRET=${AUTH_SECRET}")
fi

if [[ "${MOUNT_CODEX_AUTH}" == "1" && -d "${HOME}/.codex" ]]; then
  CODEX_AUTH_MOUNT="${HOME}/.codex:/root/.codex"
  if [[ "${CODEX_AUTH_MOUNT_MODE}" == "ro" ]]; then
    CODEX_AUTH_MOUNT="${CODEX_AUTH_MOUNT}:ro"
  fi
  DOCKER_ARGS+=(
    --user 0:0
    -e "HOME=/root"
    -v "${CODEX_AUTH_MOUNT}"
  )
else
  DOCKER_ARGS+=(--user 65534:65534)
fi

DOCKER_ARGS+=("${IMAGE}" "${CHANNEL}")

if [[ "${DRY_RUN}" == "1" ]]; then
  printf 'docker'
  for arg in "${DOCKER_ARGS[@]}"; do
    printf ' %q' "${arg}"
  done
  printf '\n'
  exit 0
fi

docker "${DOCKER_ARGS[@]}"

echo "Started ${CONTAINER} using image ${IMAGE} on channel '${CHANNEL}'."
echo "Provider: ${PROVIDER}"
echo "IRC server: ${IRC_SERVER_VALUE}:${IRC_PORT_VALUE}"
echo "IRC channel: ${CHANNEL}"
echo "Reasoning mode: ${METTACLAW_REASONING_MODE:-medium}"
if [[ "${OPENAI_KEY}" == "dummy-key-not-for-production" ]]; then
  echo "OpenAI key: placeholder"
else
  echo "OpenAI key: provided"
fi
if [[ "${AUTH_REQUIRED}" == "true" ]]; then
  echo "Startup auth secret: ${AUTH_SECRET}"
fi
echo "Logs: docker logs -f ${CONTAINER}"
echo "Stop: docker stop ${CONTAINER}"
