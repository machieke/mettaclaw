"""Thread-safe registry for versioned, self-registering runtime components."""

from dataclasses import dataclass, field
import threading

from . import interfaces
from .versioning import major_version, parse_semver


class ComponentRegistrationError(ValueError):
    """Raised when component registration is invalid."""


class ComponentNotFoundError(LookupError):
    """Raised when a component lookup cannot be resolved."""


@dataclass(frozen=True)
class ComponentDescriptor:
    interface: str
    component_id: str
    api_version: str
    description: str = ""
    metadata: dict = field(default_factory=dict)

    def api_major(self):
        return major_version(self.api_version)


@dataclass(frozen=True)
class RegisteredComponent:
    descriptor: ComponentDescriptor
    factory: object

    def create(self, *args, **kwargs):
        fn = self.factory
        if callable(fn):
            return fn(*args, **kwargs)
        return fn


class ComponentRegistry:
    def __init__(self):
        self._lock = threading.Lock()
        self._entries = {}

    def _entry_key(self, descriptor):
        iface = interfaces.normalize_interface_name(descriptor.interface)
        component_id = str(descriptor.component_id or "").strip().lower()
        version = str(descriptor.api_version or "").strip()
        return iface, component_id, version

    def _validate(self, descriptor):
        iface = interfaces.normalize_interface_name(descriptor.interface)
        if not interfaces.is_supported_interface(iface):
            raise ComponentRegistrationError(f"unsupported interface: {iface or '<empty>'}")

        component_id = str(descriptor.component_id or "").strip().lower()
        if not component_id:
            raise ComponentRegistrationError("component_id is required")

        version_text = str(descriptor.api_version or "").strip()
        try:
            major, _, _ = parse_semver(version_text)
        except ValueError as exc:
            raise ComponentRegistrationError(str(exc)) from exc

        expected_major = interfaces.supported_major(iface)
        if major != expected_major:
            raise ComponentRegistrationError(
                f"incompatible major version for interface='{iface}': got {major}, expected {expected_major}"
            )

    def _validate_factory_contract(self, descriptor, factory):
        iface = interfaces.normalize_interface_name(descriptor.interface)
        major = descriptor.api_major()
        required = interfaces.required_methods(iface, api_major=major)
        if not required:
            return

        # For class-based or object-instance components, validate method presence
        # and declared identity. For opaque function factories we cannot safely
        # introspect the produced object here, so we skip strict contract checks.
        candidate = None
        if isinstance(factory, type):
            candidate = factory
        elif not callable(factory):
            candidate = factory
        if candidate is None:
            return

        declared_component_id = str(getattr(candidate, "component_id", "") or "").strip().lower()
        if not declared_component_id:
            raise ComponentRegistrationError(
                f"component '{descriptor.component_id}' must declare component_id attribute for interface='{iface}'"
            )
        if declared_component_id != str(descriptor.component_id or "").strip().lower():
            raise ComponentRegistrationError(
                f"component_id mismatch: descriptor='{descriptor.component_id}' class='{declared_component_id}'"
            )

        declared_api_version = str(getattr(candidate, "api_version", "") or "").strip()
        if not declared_api_version:
            raise ComponentRegistrationError(
                f"component '{descriptor.component_id}' must declare api_version attribute for interface='{iface}'"
            )
        if declared_api_version != str(descriptor.api_version or "").strip():
            raise ComponentRegistrationError(
                f"api_version mismatch: descriptor='{descriptor.api_version}' class='{declared_api_version}'"
            )

        missing = [name for name in required if not callable(getattr(candidate, name, None))]
        if missing:
            missing_text = ", ".join(missing)
            raise ComponentRegistrationError(
                f"component '{descriptor.component_id}' missing required methods for interface='{iface}' v{major}: "
                f"{missing_text}"
            )

    def register(self, descriptor, factory):
        self._validate(descriptor)
        self._validate_factory_contract(descriptor, factory)
        key = self._entry_key(descriptor)
        with self._lock:
            if key in self._entries:
                iface, component_id, version = key
                raise ComponentRegistrationError(
                    f"duplicate component registration: interface={iface} component_id={component_id} version={version}"
                )
            self._entries[key] = RegisteredComponent(descriptor=descriptor, factory=factory)
        return True

    def list_components(self, interface_name="", api_major=None):
        iface_filter = interfaces.normalize_interface_name(interface_name)
        with self._lock:
            items = list(self._entries.values())
        filtered = []
        for item in items:
            desc = item.descriptor
            iface = interfaces.normalize_interface_name(desc.interface)
            if iface_filter and iface != iface_filter:
                continue
            if api_major is not None and desc.api_major() != int(api_major):
                continue
            filtered.append(item)
        return sorted(
            filtered,
            key=lambda x: (
                interfaces.normalize_interface_name(x.descriptor.interface),
                str(x.descriptor.component_id or "").strip().lower(),
                parse_semver(x.descriptor.api_version),
            ),
        )

    def resolve(self, interface_name, component_id="", api_major=None):
        iface = interfaces.normalize_interface_name(interface_name)
        if not interfaces.is_supported_interface(iface):
            raise ComponentNotFoundError(f"unsupported interface: {iface or '<empty>'}")

        target_major = int(api_major) if api_major is not None else int(interfaces.supported_major(iface))
        target_id = str(component_id or "").strip().lower()

        candidates = []
        for item in self.list_components(interface_name=iface, api_major=target_major):
            desc = item.descriptor
            if target_id and str(desc.component_id or "").strip().lower() != target_id:
                continue
            candidates.append(item)

        if not candidates:
            token = f"{iface}:{target_id or '*'}:v{target_major}"
            raise ComponentNotFoundError(f"component not found: {token}")

        def _priority(value):
            raw = (value.descriptor.metadata or {}).get("priority", 0)
            try:
                return int(str(raw).strip())
            except Exception:
                return 0

        return sorted(
            candidates,
            key=lambda x: (
                _priority(x),
                parse_semver(x.descriptor.api_version),
                str(x.descriptor.component_id or "").strip().lower(),
            ),
            reverse=True,
        )[0]


_GLOBAL_REGISTRY_LOCK = threading.Lock()
_GLOBAL_REGISTRY = None


def get_global_registry():
    global _GLOBAL_REGISTRY
    with _GLOBAL_REGISTRY_LOCK:
        if _GLOBAL_REGISTRY is None:
            _GLOBAL_REGISTRY = ComponentRegistry()
        return _GLOBAL_REGISTRY


def reset_global_registry():
    global _GLOBAL_REGISTRY
    with _GLOBAL_REGISTRY_LOCK:
        _GLOBAL_REGISTRY = ComponentRegistry()
        return _GLOBAL_REGISTRY


def register_component(
    *,
    interface,
    component_id,
    api_version,
    description="",
    metadata=None,
    registry=None,
):
    descriptor = ComponentDescriptor(
        interface=interfaces.normalize_interface_name(interface),
        component_id=str(component_id or "").strip().lower(),
        api_version=str(api_version or "").strip(),
        description=str(description or ""),
        metadata=dict(metadata or {}),
    )

    def _decorator(factory):
        target_registry = registry or get_global_registry()
        target_registry.register(descriptor, factory)
        return factory

    return _decorator
