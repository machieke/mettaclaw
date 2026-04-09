"""Default component selection helpers per interface."""

import os

from .interfaces import is_supported_interface, normalize_interface_name
from .loader import load_components
from .registry import ComponentNotFoundError, get_global_registry


def _env_key(interface_name):
    iface = normalize_interface_name(interface_name)
    return f"METTACLAW_{iface.upper()}_COMPONENT"


def _normalize_interface(interface_name):
    iface = normalize_interface_name(interface_name)
    if not is_supported_interface(iface):
        raise ValueError(f"unsupported interface: {iface or '<empty>'}")
    return iface


def get_default(interface_name, auto_load=True):
    iface = _normalize_interface(interface_name)
    key = _env_key(iface)
    configured = str(os.getenv(key, "") or "").strip().lower()
    if configured:
        return configured

    if auto_load:
        load_components(strict=False)

    registry = get_global_registry()
    if auto_load and not registry.list_components(interface_name=iface, api_major=1):
        # If modules were previously imported but registry was reset, a force reload
        # is required to replay registration decorators.
        load_components(strict=False, force_reload=True)
    try:
        entry = registry.resolve(iface, api_major=1)
    except ComponentNotFoundError:
        return ""
    return str(getattr(entry.descriptor, "component_id", "") or "").strip().lower()


def set_default(interface_name, component_id, validate=True, auto_load=True):
    iface = _normalize_interface(interface_name)
    key = _env_key(iface)
    target = str(component_id or "").strip().lower()

    if not target:
        os.environ.pop(key, None)
        return get_default(iface, auto_load=auto_load)

    if validate:
        if auto_load:
            load_components(strict=False)
        registry = get_global_registry()
        if auto_load and not registry.list_components(interface_name=iface, api_major=1):
            load_components(strict=False, force_reload=True)
        try:
            registry.resolve(iface, component_id=target, api_major=1)
        except ComponentNotFoundError as exc:
            raise ValueError(f"unknown component for interface '{iface}': {target}") from exc

    os.environ[key] = target
    return target
