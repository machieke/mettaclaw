"""AuthZ adapter over existing policy_management engine."""

import os
import sys

from runtime.contracts.authz_v1 import AuthZDecision
from runtime.registry import register_component

try:
    import policy_management
except Exception:
    here = os.path.dirname(__file__)
    src_dir = os.path.join(os.path.dirname(os.path.dirname(here)), "src")
    if src_dir and src_dir not in sys.path:
        sys.path.append(src_dir)
    import policy_management


def _norm(value):
    return str(value or "").strip().lower()


@register_component(
    interface="authz",
    component_id="policy-engine",
    api_version="1.0.0",
    description="Capability policy engine authorization adapter",
    metadata={"priority": 10},
)
class PolicyEngineAuthZProviderV1:
    component_id = "policy-engine"
    api_version = "1.0.0"

    def _engine(self):
        return policy_management.get_engine()

    def _ensure_capability(self, capability_name):
        name = _norm(capability_name)
        if not name or name == "*":
            return
        engine = self._engine()
        try:
            existing = set(engine.capability_names())
        except Exception:
            existing = set()
        if name not in existing:
            engine.register_capability(
                policy_management.CapabilityDefinition(
                    name=name,
                    description=name,
                    side_effecting=True,
                )
            )

    def decide(self, capability, actor="", channel="", target=""):
        cap_name = _norm(capability)
        self._ensure_capability(cap_name)
        decision = self._engine().decide(
            cap_name,
            actor=str(actor or ""),
            channel=str(channel or ""),
            target=str(target or ""),
        )
        return AuthZDecision(
            capability=str(decision.capability or ""),
            allowed=bool(decision.allowed),
            role=str(decision.role or ""),
            reason=str(decision.reason or ""),
        )

    def describe_policy(self, actor="", channel=""):
        return str(
            self._engine().describe_policy(
                actor=str(actor or ""),
                channel=str(channel or ""),
            )
            or ""
        )

    def mutate(self, actor, channel, action, role="", capability="", user=""):
        cap_name = _norm(capability)
        self._ensure_capability(cap_name)
        return self._engine().mutate_dynamic_policy(
            actor=str(actor or ""),
            channel=str(channel or ""),
            action=_norm(action),
            role=_norm(role),
            capability=cap_name,
            user=_norm(user),
        )
