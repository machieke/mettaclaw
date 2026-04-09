"""Component module loader for self-registration side-effects."""

import importlib
import pkgutil
import sys

from .interfaces import ALL_INTERFACES, is_supported_interface, normalize_interface_name


def discover_interface_component_modules(interface_name):
    """Discover all component modules under <interface_name> package at src/<interface_name>/"""
    iface = normalize_interface_name(interface_name)
    if not is_supported_interface(iface):
        return tuple()

    package_name = f"{iface}"
    modules = []
    try:
        package = importlib.import_module(package_name)
        package_paths = list(getattr(package, "__path__", []) or [])
    except Exception:
        return tuple()

    for module_info in pkgutil.iter_modules(package_paths):
        name = str(getattr(module_info, "name", "") or "").strip()
        if not name or name.startswith("_"):
            continue
        if bool(getattr(module_info, "ispkg", False)):
            continue
        modules.append(f"{package_name}.{name}")
    return tuple(sorted(modules))


def discover_llm_component_modules():
    """Compatibility wrapper for legacy tests/tooling."""
    return discover_interface_component_modules("llm")


def default_component_modules():
    modules = []
    for iface in ALL_INTERFACES:
        modules.extend(discover_interface_component_modules(iface))
    return tuple(modules)


# Compatibility export: snapshot of defaults at import time.
# Dynamic discovery still happens per-call in load_components().
DEFAULT_COMPONENT_MODULES = default_component_modules()


def load_components(modules=None, strict=False, force_reload=False):
    targets = tuple(modules or default_component_modules())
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
