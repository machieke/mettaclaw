"""Interface identifiers and supported major API versions."""

INTERFACE_COMMCHANNEL = "commchannel"
INTERFACE_SKILL = "skill"
INTERFACE_LLM = "llm"
INTERFACE_MEMORY = "memory"
INTERFACE_SEARCH = "search"
INTERFACE_AUTHN = "authn"
INTERFACE_AUTHZ = "authz"

ALL_INTERFACES = (
    INTERFACE_COMMCHANNEL,
    INTERFACE_SKILL,
    INTERFACE_LLM,
    INTERFACE_MEMORY,
    INTERFACE_SEARCH,
    INTERFACE_AUTHN,
    INTERFACE_AUTHZ,
)

SUPPORTED_INTERFACE_MAJORS = {
    INTERFACE_COMMCHANNEL: 1,
    INTERFACE_SKILL: 1,
    INTERFACE_LLM: 1,
    INTERFACE_MEMORY: 1,
    INTERFACE_SEARCH: 1,
    INTERFACE_AUTHN: 1,
    INTERFACE_AUTHZ: 1,
}

REQUIRED_INTERFACE_METHODS = {
    (INTERFACE_COMMCHANNEL, 1): ("start", "stop", "poll", "send"),
    (INTERFACE_SKILL, 1): ("list_skills", "invoke"),
    (INTERFACE_LLM, 1): ("generate",),
    (
        INTERFACE_MEMORY,
        1,
    ): (
        "getHistory",
        "addToHistory",
        "appendToHistory",
        "remember",
        "query",
        "episodes",
        "query_rows",
        "query_text",
    ),
    (INTERFACE_SEARCH, 1): ("search",),
    (INTERFACE_AUTHN, 1): ("bootstrap", "authenticate"),
    (INTERFACE_AUTHZ, 1): ("decide", "describe_policy", "mutate"),
}


def normalize_interface_name(name):
    return str(name or "").strip().lower()


def is_supported_interface(name):
    return normalize_interface_name(name) in SUPPORTED_INTERFACE_MAJORS


def supported_major(name):
    key = normalize_interface_name(name)
    return SUPPORTED_INTERFACE_MAJORS.get(key)


def required_methods(name, api_major=None):
    key = normalize_interface_name(name)
    major = supported_major(key) if api_major is None else int(api_major)
    return tuple(REQUIRED_INTERFACE_METHODS.get((key, major), ()))
