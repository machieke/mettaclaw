import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime import interfaces
from runtime.registry import (
    ComponentDescriptor,
    ComponentNotFoundError,
    ComponentRegistrationError,
    ComponentRegistry,
    get_global_registry,
    register_component,
    reset_global_registry,
)


class ComponentRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = ComponentRegistry()

    def test_register_and_resolve_component(self):
        descriptor = ComponentDescriptor(
            interface=interfaces.INTERFACE_LLM,
            component_id="openai",
            api_version="1.0.0",
        )
        self.registry.register(descriptor, lambda: "ok")
        resolved = self.registry.resolve("llm", component_id="openai")
        self.assertEqual(resolved.descriptor.interface, interfaces.INTERFACE_LLM)
        self.assertEqual(resolved.descriptor.component_id, "openai")
        self.assertEqual(resolved.descriptor.api_version, "1.0.0")

    def test_rejects_unknown_interface(self):
        descriptor = ComponentDescriptor(
            interface="unknown",
            component_id="x",
            api_version="1.0.0",
        )
        with self.assertRaises(ComponentRegistrationError):
            self.registry.register(descriptor, lambda: None)

    def test_rejects_invalid_semver(self):
        descriptor = ComponentDescriptor(
            interface=interfaces.INTERFACE_MEMORY,
            component_id="chroma",
            api_version="v1",
        )
        with self.assertRaises(ComponentRegistrationError):
            self.registry.register(descriptor, lambda: None)

    def test_rejects_major_version_mismatch(self):
        descriptor = ComponentDescriptor(
            interface=interfaces.INTERFACE_AUTHN,
            component_id="secret",
            api_version="2.0.0",
        )
        with self.assertRaises(ComponentRegistrationError):
            self.registry.register(descriptor, lambda: None)

    def test_rejects_duplicate_registration(self):
        descriptor = ComponentDescriptor(
            interface=interfaces.INTERFACE_AUTHZ,
            component_id="policy",
            api_version="1.0.0",
        )
        self.registry.register(descriptor, lambda: "first")
        with self.assertRaises(ComponentRegistrationError):
            self.registry.register(descriptor, lambda: "second")

    def test_resolve_prefers_newer_semver_for_same_component(self):
        old = ComponentDescriptor(
            interface=interfaces.INTERFACE_MEMORY,
            component_id="chroma",
            api_version="1.0.0",
        )
        new = ComponentDescriptor(
            interface=interfaces.INTERFACE_MEMORY,
            component_id="chroma",
            api_version="1.2.0",
        )
        self.registry.register(old, lambda: "old")
        self.registry.register(new, lambda: "new")
        resolved = self.registry.resolve("memory", component_id="chroma")
        self.assertEqual(resolved.descriptor.api_version, "1.2.0")

    def test_resolve_prefers_higher_priority_without_component_hint(self):
        first = ComponentDescriptor(
            interface=interfaces.INTERFACE_LLM,
            component_id="provider-a",
            api_version="1.5.0",
            metadata={"priority": 0},
        )
        second = ComponentDescriptor(
            interface=interfaces.INTERFACE_LLM,
            component_id="provider-b",
            api_version="1.0.0",
            metadata={"priority": 10},
        )
        self.registry.register(first, lambda: "a")
        self.registry.register(second, lambda: "b")
        resolved = self.registry.resolve("llm")
        self.assertEqual(resolved.descriptor.component_id, "provider-b")

    def test_resolve_raises_for_missing_component(self):
        with self.assertRaises(ComponentNotFoundError):
            self.registry.resolve("commchannel", component_id="irc")

    def test_rejects_class_without_required_interface_methods(self):
        descriptor = ComponentDescriptor(
            interface=interfaces.INTERFACE_LLM,
            component_id="bad-llm",
            api_version="1.0.0",
        )

        class BadLLM:
            component_id = "bad-llm"
            api_version = "1.0.0"

        with self.assertRaises(ComponentRegistrationError):
            self.registry.register(descriptor, BadLLM)

    def test_rejects_class_with_mismatched_declared_component_id(self):
        descriptor = ComponentDescriptor(
            interface=interfaces.INTERFACE_LLM,
            component_id="good-llm",
            api_version="1.0.0",
        )

        class WrongIdLLM:
            component_id = "other-llm"
            api_version = "1.0.0"

            def generate(self, request):
                return request

        with self.assertRaises(ComponentRegistrationError):
            self.registry.register(descriptor, WrongIdLLM)


class ComponentDecoratorTests(unittest.TestCase):
    def setUp(self):
        reset_global_registry()

    def test_register_component_decorator_registers_factory(self):
        @register_component(
            interface="memory",
            component_id="chroma",
            api_version="1.0.0",
            description="Chroma-backed memory provider",
            metadata={"priority": 5},
        )
        def memory_factory():
            return {"ok": True}

        registry = get_global_registry()
        found = registry.resolve("memory", component_id="chroma")
        self.assertEqual(found.descriptor.component_id, "chroma")
        self.assertEqual(found.descriptor.api_version, "1.0.0")
        self.assertEqual(found.create(), {"ok": True})


if __name__ == "__main__":
    unittest.main(verbosity=2)
