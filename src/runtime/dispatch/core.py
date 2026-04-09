"""Generic component dispatch helpers."""

import re

from ..defaults import get_default
from ..interfaces import is_supported_interface, normalize_interface_name
from ..loader import load_components
from ..registry import ComponentNotFoundError, get_global_registry

_ATOM_WRAPPER_RE = re.compile(r"^(?:Atom|Symbol)\((.+)\)$", re.IGNORECASE)


def _normalize_token(value, lower=True):
    raw = str(value or "").strip()
    for _ in range(2):
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
            raw = raw[1:-1].strip()
    wrapped = _ATOM_WRAPPER_RE.match(raw)
    if wrapped is not None:
        raw = wrapped.group(1).strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
            raw = raw[1:-1].strip()
    return raw.lower() if lower else raw


def _prepare_llm_generate_args(args):
    if args and hasattr(args[0], "prompt"):
        return args, False

    try:
        from capability_types.llm_v1 import LLMRequest
    except Exception:
        return args, False

    prompt = str(args[0] if len(args) >= 1 else "" or "")
    model = str(args[1] if len(args) >= 2 else "gpt-5.4" or "gpt-5.4")
    try:
        max_tokens = int(str(args[2]).strip()) if len(args) >= 3 else 6000
    except Exception:
        max_tokens = 6000
    effort = str(args[3] if len(args) >= 4 else "medium" or "medium")
    request = LLMRequest(
        prompt=prompt,
        model=model,
        max_output_tokens=max_tokens,
        reasoning_effort=effort,
        metadata={},
    )
    return (request,), True


def _dispatch(interface_name, component_id, method_name, *args):
    """Resolve and call a method on a component implementation.

    Args:
      interface_name: runtime interface id (e.g., "search", "commchannel")
      component_id: explicit implementation id; empty resolves current default
      method_name: method to call on resolved component
      *args: positional args for the method
    """
    iface = normalize_interface_name(_normalize_token(interface_name, lower=True))
    if not is_supported_interface(iface):
        raise ValueError(f"unsupported interface: {iface or '<empty>'}")

    target_component = _normalize_token(component_id, lower=True)
    if not target_component:
        target_component = str(get_default(iface, auto_load=True) or "").strip().lower()

    load_components(strict=False)
    registry = get_global_registry()
    if not registry.list_components(interface_name=iface, api_major=1):
        load_components(strict=False, force_reload=True)

    try:
        entry = registry.resolve(iface, component_id=target_component if target_component else "", api_major=1)
    except ComponentNotFoundError:
        return None

    try:
        component = entry.create()
    except Exception:
        return None
    if component is None:
        return None

    method_name_text = _normalize_token(method_name, lower=False)
    method = getattr(component, method_name_text, None)
    if not callable(method):
        return None

    call_args = args
    unwrap_llm_text = False
    if iface == "llm" and method_name_text == "generate":
        call_args, unwrap_llm_text = _prepare_llm_generate_args(args)

    try:
        out = method(*call_args)
    except Exception:
        return None
    if iface == "llm" and method_name_text == "generate" and unwrap_llm_text:
        return str(getattr(out, "text", out) or "")
    return out


def dispatch_component(interface_name, component_id, method_name, *args):
    """Dispatch to explicit component id (or default when empty)."""
    return _dispatch(interface_name, component_id, method_name, *args)


def _split_default_target(interface_or_target, method_name_or_arg, args):
    target_text = _normalize_token(interface_or_target, lower=False)
    if "." in target_text:
        iface_text, method_text = target_text.split(".", 1)
        iface = _normalize_token(iface_text, lower=True)
        method_name = _normalize_token(method_text, lower=False)
        call_args = (() if method_name_or_arg is None else (method_name_or_arg,)) + tuple(args)
        return iface, method_name, call_args

    iface = _normalize_token(interface_or_target, lower=True)
    method_name = _normalize_token(method_name_or_arg, lower=False)
    return iface, method_name, tuple(args)


def dispatch_default(interface_or_target, method_name_or_arg=None, *args):
    """Dispatch to the currently resolved default implementation.

    Supported forms:
      - dispatch_default("llm", "generate", ...)
      - dispatch_default("llm.generate", ...)
    """
    iface, method_name, call_args = _split_default_target(interface_or_target, method_name_or_arg, args)
    return _dispatch(iface, "", method_name, *call_args)
