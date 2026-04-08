"""Component module loader for self-registration side-effects."""

import importlib
import sys


DEFAULT_COMPONENT_MODULES = (
    "runtime.adapters.commchannel_dispatcher_v1",
    "runtime.adapters.skill_static_v1",
    "runtime.adapters.llm_helper_v1",
    "runtime.adapters.memory_chroma_v1",
    "runtime.adapters.authn_secret_v1",
    "runtime.adapters.authz_policy_v1",
)


def load_components(modules=None, strict=False, force_reload=False):
    targets = tuple(modules or DEFAULT_COMPONENT_MODULES)
    loaded = []
    errors = {}
    for module_name in targets:
        try:
            if force_reload and module_name in sys.modules:
                importlib.reload(sys.modules[module_name])
            else:
                importlib.import_module(module_name)
            loaded.append(module_name)
        except Exception as exc:
            errors[module_name] = exc
            if strict:
                raise
    return loaded, errors
