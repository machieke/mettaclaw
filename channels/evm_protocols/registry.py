from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple


PrepareHandler = Callable[[Dict[str, Any], Dict[str, Any], Dict[str, Callable[..., Any]]], Dict[str, Any]]
LiveFallbackHandler = Callable[[str, Dict[str, Any]], str]


@dataclass(frozen=True)
class ConfigParam:
    key: str
    env_var: str
    default: Any
    value_type: str = "int"


@dataclass
class ProtocolPlugin:
    name: str
    adapter_env_var: str
    adapter_config_key: str
    config_params: Tuple[ConfigParam, ...] = ()
    prepare_actions: Dict[str, PrepareHandler] = field(default_factory=dict)
    intent_groups: Dict[str, str] = field(default_factory=dict)
    live_tx_hash_fallback: Optional[LiveFallbackHandler] = None


class ProtocolRegistry:
    def __init__(self):
        self._plugins = {}
        self._intent_groups = {}

    def register(self, plugin):
        if plugin.name in self._plugins:
            raise ValueError(f"Duplicate protocol plugin: {plugin.name}")
        for action_name in plugin.prepare_actions:
            if not action_name:
                raise ValueError(f"Protocol {plugin.name} has empty action name")
        for intent_kind, group in plugin.intent_groups.items():
            if intent_kind in self._intent_groups:
                raise ValueError(f"Intent kind already registered: {intent_kind}")
            self._intent_groups[intent_kind] = (plugin.name, group)
        self._plugins[plugin.name] = plugin

    def get_plugin(self, name):
        return self._plugins.get(name)

    def iter_plugins(self):
        return tuple(self._plugins.values())

    def get_prepare_handler(self, protocol, action_name):
        plugin = self.get_plugin(protocol)
        if not plugin:
            return None
        return plugin.prepare_actions.get(action_name)

    def resolve_intent_kind(self, intent_kind):
        pair = self._intent_groups.get(intent_kind)
        if not pair:
            return None, None
        plugin_name, group = pair
        return self._plugins.get(plugin_name), group


registry = ProtocolRegistry()
