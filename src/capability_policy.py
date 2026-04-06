"""Policy engine for role/capability decisions and dynamic policy mutation in MeTTa files."""

import hashlib
import os
import sys
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone

try:
    import capability_policy_store
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import capability_policy_store


@dataclass(frozen=True)
class CapabilityDefinition:
    name: str
    description: str = ""
    side_effecting: bool = True


@dataclass(frozen=True)
class PolicyDecision:
    capability: str
    allowed: bool
    role: str
    reason: str


class CapabilityPolicyInterface(ABC):
    @abstractmethod
    def register_capability(self, capability: CapabilityDefinition):
        raise NotImplementedError

    @abstractmethod
    def decide(self, capability: str, actor: str, channel: str, target: str = "") -> PolicyDecision:
        raise NotImplementedError

    @abstractmethod
    def mutate_dynamic_policy(
        self,
        actor: str,
        channel: str,
        action: str,
        role: str = "",
        capability: str = "",
        user: str = "",
    ):
        raise NotImplementedError


def _norm(value):
    return str(value or "").strip().lower()


def _now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class CapabilityPolicyEngine(CapabilityPolicyInterface):
    def __init__(self):
        self._lock = threading.Lock()
        self._store = capability_policy_store.PolicyStore()
        self._capabilities = {}
        self._static_roles = {}
        self._dynamic_roles = {}
        self._static_policies = {}
        self._dynamic_policies = {}
        self._load_policies()

    def _normalize_list(self, values):
        if values is None:
            return []
        if isinstance(values, (list, tuple, set)):
            source = values
        else:
            source = [values]
        return sorted({_norm(item) for item in source if _norm(item)})

    def _load_policies(self):
        static_roles, dynamic_roles, static_policies, dynamic_policies = self._store.load_policies()
        self._static_roles = static_roles
        self._dynamic_roles = dynamic_roles
        self._static_policies = static_policies
        self._dynamic_policies = dynamic_policies

    def _save_dynamic_roles(self):
        self._store.save_dynamic_roles(self._dynamic_roles)

    def _save_dynamic_policies(self):
        self._store.save_dynamic_policies(self._dynamic_policies)

    def _audit(self, actor, channel, capability, role, allowed, reason, target=""):
        actor_name = _norm(actor) or "unknown"
        channel_name = _norm(channel) or "unknown"
        capability_name = _norm(capability) or "unknown"
        role_name = _norm(role) or "unknown"
        target_hash = ""
        target_text = str(target or "").strip()
        if target_text:
            target_hash = hashlib.sha256(target_text.encode("utf-8")).hexdigest()[:12]
        print(
            f"[policy] time={_now_utc()} actor={actor_name} channel={channel_name} role={role_name} "
            f"capability={capability_name} decision={'allow' if allowed else 'deny'} reason={reason} target_hash={target_hash}",
            flush=True,
        )

    def register_capability(self, capability: CapabilityDefinition):
        name = _norm(capability.name)
        if not name:
            return False
        with self._lock:
            self._capabilities[name] = capability
        return True

    def capability_names(self):
        with self._lock:
            return sorted(self._capabilities.keys())

    def _actor_role_unlocked(self, actor, channel):
        actor_name = _norm(actor)
        channel_name = _norm(channel)
        dynamic_channel_user_roles = self._dynamic_roles.get("channel_user_roles") or {}
        channel_dynamic_roles = dynamic_channel_user_roles.get(channel_name) or {}
        if actor_name and actor_name in channel_dynamic_roles:
            return _norm(channel_dynamic_roles.get(actor_name))
        static_channel_user_roles = self._static_roles.get("channel_user_roles") or {}
        channel_static_roles = static_channel_user_roles.get(channel_name) or {}
        if actor_name and actor_name in channel_static_roles:
            return _norm(channel_static_roles.get(actor_name))
        user_roles = self._dynamic_roles.get("user_roles") or {}
        if actor_name and actor_name in user_roles:
            return _norm(user_roles.get(actor_name))
        static_user_roles = self._static_roles.get("user_roles") or {}
        if actor_name and actor_name in static_user_roles:
            return _norm(static_user_roles.get(actor_name))
        channel_roles = self._static_roles.get("channel_roles") or {}
        if channel_name and channel_name in channel_roles:
            return _norm(channel_roles.get(channel_name))
        return _norm(self._static_roles.get("default_role")) or "untrusted/public"

    def _role_allows_static_unlocked(self, role, capability):
        role_name = _norm(role)
        cap_name = _norm(capability)
        caps = set((_norm(x) for x in (self._static_policies.get("role_capabilities", {}).get(role_name) or [])))
        if "*" in caps:
            return True
        return cap_name in caps

    def _dynamic_allows_unlocked(self, role, capability):
        role_name = _norm(role)
        cap_name = _norm(capability)
        caps = set((_norm(x) for x in (self._dynamic_policies.get("allow", {}).get(role_name) or [])))
        if "*" in caps:
            return True
        return cap_name in caps

    def _dynamic_denies_unlocked(self, role, capability):
        role_name = _norm(role)
        cap_name = _norm(capability)
        caps = set((_norm(x) for x in (self._dynamic_policies.get("deny", {}).get(role_name) or [])))
        if "*" in caps:
            return True
        return cap_name in caps

    def _policy_admin_map_unlocked(self):
        policy_admin_map = {}
        for mapping in (
            self._static_policies.get("policy_admin_roles") or {},
            self._dynamic_policies.get("policy_admin_roles") or {},
        ):
            for target_policy, admin_roles in mapping.items():
                target = _norm(target_policy)
                if not target:
                    continue
                merged = set(policy_admin_map.get(target) or [])
                merged.update(self._normalize_list(admin_roles))
                if merged:
                    policy_admin_map[target] = sorted(merged)
        return policy_admin_map

    def _is_policy_admin_for_role_unlocked(self, actor_role, target_role):
        actor_role_name = _norm(actor_role)
        target_role_name = _norm(target_role)
        if not actor_role_name or not target_role_name:
            return False
        policy_admin_map = self._policy_admin_map_unlocked()
        allowed = set(policy_admin_map.get(target_role_name) or [])
        allowed.update(policy_admin_map.get("*") or [])
        return actor_role_name in allowed

    def _role_admin_map_unlocked(self):
        role_admins = {}
        for mapping in (
            self._static_roles.get("role_admin_roles") or {},
            self._dynamic_roles.get("role_admin_roles") or {},
        ):
            for target_role, admin_roles in mapping.items():
                target = _norm(target_role)
                if not target:
                    continue
                merged = set(role_admins.get(target) or [])
                merged.update(self._normalize_list(admin_roles))
                if merged:
                    role_admins[target] = sorted(merged)
        return role_admins

    def _is_role_admin_for_role_unlocked(self, actor_role, target_role):
        actor_role_name = _norm(actor_role)
        target_role_name = _norm(target_role)
        if not actor_role_name or not target_role_name:
            return False
        role_admin_map = self._role_admin_map_unlocked()
        allowed = set(role_admin_map.get(target_role_name) or [])
        allowed.update(role_admin_map.get("*") or [])
        return actor_role_name in allowed

    def decide(self, capability, actor="", channel="", target=""):
        cap_name = _norm(capability)
        actor_name = _norm(actor)
        channel_name = _norm(channel)
        with self._lock:
            role = self._actor_role_unlocked(actor_name, channel_name)
            if not cap_name or cap_name not in self._capabilities:
                decision = PolicyDecision(capability=cap_name or "unknown", allowed=False, role=role, reason="unregistered capability")
                self._audit(actor_name, channel_name, cap_name, role, False, decision.reason, target=target)
                return decision
            if cap_name in set((_norm(x) for x in (self._static_policies.get("always_denied") or []))):
                decision = PolicyDecision(capability=cap_name, allowed=False, role=role, reason="always denied by static policy")
                self._audit(actor_name, channel_name, cap_name, role, False, decision.reason, target=target)
                return decision
            allowed = self._role_allows_static_unlocked(role, cap_name)
            reason = "allowed by static policy" if allowed else "not allowed by static policy"
            if self._dynamic_allows_unlocked(role, cap_name):
                allowed = True
                reason = "allowed by dynamic policy"
            if self._dynamic_denies_unlocked(role, cap_name):
                allowed = False
                reason = "denied by dynamic policy"
            decision = PolicyDecision(capability=cap_name, allowed=bool(allowed), role=role, reason=reason)
            self._audit(actor_name, channel_name, cap_name, role, decision.allowed, decision.reason, target=target)
            return decision

    def mutate_dynamic_policy(self, actor, channel, action, role="", capability="", user=""):
        actor_name = _norm(actor)
        channel_name = _norm(channel)
        action_name = _norm(action)
        role_name = _norm(role)
        cap_name = _norm(capability)
        user_name = _norm(user)
        with self._lock:
            if action_name == "bootstrap-secret-admin":
                target_user = user_name or actor_name
                target_channel = channel_name
                target_role = role_name or "trusted-admin"
                if not target_user:
                    return False, "missing user for bootstrap admin"
                if not target_channel:
                    return False, "missing channel for bootstrap admin"
                channel_user_roles = self._dynamic_roles.get("channel_user_roles") or {}
                role_map = dict(channel_user_roles.get(target_channel) or {})
                role_map[target_user] = target_role
                channel_user_roles[target_channel] = role_map
                self._dynamic_roles["channel_user_roles"] = channel_user_roles
                self._save_dynamic_roles()
                return True, f"bootstrap admin granted: user={target_user} channel={target_channel} role={target_role}"
            if action_name == "renounce-role":
                if not actor_name:
                    return False, "missing actor"
                dynamic_channel_user_roles = self._dynamic_roles.get("channel_user_roles") or {}
                channel_dynamic_roles = dict(dynamic_channel_user_roles.get(channel_name) or {})
                if actor_name in channel_dynamic_roles:
                    channel_dynamic_roles.pop(actor_name, None)
                    if channel_dynamic_roles:
                        dynamic_channel_user_roles[channel_name] = channel_dynamic_roles
                    elif channel_name in dynamic_channel_user_roles:
                        dynamic_channel_user_roles.pop(channel_name, None)
                    self._dynamic_roles["channel_user_roles"] = dynamic_channel_user_roles
                    self._save_dynamic_roles()
                    return True, f"user role removed in channel {channel_name}: {actor_name}"
                static_channel_user_roles = self._static_roles.get("channel_user_roles") or {}
                channel_static_roles = static_channel_user_roles.get(channel_name) or {}
                if actor_name in channel_static_roles:
                    return False, "cannot renounce static channel role; edit static roles file"
                user_roles = self._dynamic_roles.get("user_roles") or {}
                if actor_name in user_roles:
                    user_roles.pop(actor_name, None)
                    self._dynamic_roles["user_roles"] = user_roles
                    self._save_dynamic_roles()
                    return True, f"user role removed: {actor_name}"
                static_user_roles = self._static_roles.get("user_roles") or {}
                if actor_name in static_user_roles:
                    return False, "cannot renounce static role; edit static roles file"
                return False, "no dynamic role set for actor"

            actor_role = self._actor_role_unlocked(actor_name, channel_name)
            if action_name in {"allow", "deny", "unallow", "undeny"}:
                if not role_name:
                    return False, "missing role"
                if not self._is_policy_admin_for_role_unlocked(actor_role, role_name):
                    return False, f"policy admin role required for role '{role_name}' (current role: {actor_role})"
                if not cap_name:
                    return False, "missing capability"
                if cap_name != "*" and cap_name not in self._capabilities:
                    return False, f"unknown capability: {cap_name}"
                key = "allow" if action_name in {"allow", "unallow"} else "deny"
                role_map = self._dynamic_policies.get(key) or {}
                caps = set((_norm(x) for x in (role_map.get(role_name) or [])))
                if action_name in {"allow", "deny"}:
                    caps.add(cap_name)
                else:
                    caps.discard(cap_name)
                if caps:
                    role_map[role_name] = sorted(caps)
                elif role_name in role_map:
                    role_map.pop(role_name, None)
                self._dynamic_policies[key] = role_map
                self._save_dynamic_policies()
                return True, f"dynamic policy updated: {action_name} role={role_name} capability={cap_name}"
            if action_name in {"set-policy-admin", "unset-policy-admin"}:
                target_role_name = role_name
                admin_role_name = cap_name
                if not target_role_name:
                    return False, "missing target role"
                if not admin_role_name:
                    return False, "missing admin role"
                if not self._is_policy_admin_for_role_unlocked(actor_role, target_role_name):
                    return False, f"policy admin role required for role '{target_role_name}' (current role: {actor_role})"
                policy_admin_map = self._dynamic_policies.get("policy_admin_roles") or {}
                admin_roles = set(policy_admin_map.get(target_role_name) or [])
                if action_name == "set-policy-admin":
                    admin_roles.add(admin_role_name)
                else:
                    admin_roles.discard(admin_role_name)
                if admin_roles:
                    policy_admin_map[target_role_name] = sorted(admin_roles)
                elif target_role_name in policy_admin_map:
                    policy_admin_map.pop(target_role_name, None)
                self._dynamic_policies["policy_admin_roles"] = policy_admin_map
                self._save_dynamic_policies()
                return True, f"policy admin updated: {action_name} target={target_role_name} admin_role={admin_role_name}"
            if action_name in {"set-role-admin", "unset-role-admin"}:
                target_role_name = role_name
                admin_role_name = cap_name
                if not target_role_name:
                    return False, "missing target role"
                if not admin_role_name:
                    return False, "missing admin role"
                if not self._is_policy_admin_for_role_unlocked(actor_role, target_role_name):
                    return False, f"policy admin role required for role '{target_role_name}' (current role: {actor_role})"
                role_admin_map = self._dynamic_roles.get("role_admin_roles") or {}
                admin_roles = set(role_admin_map.get(target_role_name) or [])
                if action_name == "set-role-admin":
                    admin_roles.add(admin_role_name)
                else:
                    admin_roles.discard(admin_role_name)
                if admin_roles:
                    role_admin_map[target_role_name] = sorted(admin_roles)
                elif target_role_name in role_admin_map:
                    role_admin_map.pop(target_role_name, None)
                self._dynamic_roles["role_admin_roles"] = role_admin_map
                self._save_dynamic_roles()
                return True, f"role admin updated: {action_name} target={target_role_name} admin_role={admin_role_name}"
            if action_name == "set-role":
                if not user_name or not role_name:
                    return False, "missing user or role"
                if not channel_name:
                    return False, "missing channel"
                if not self._is_role_admin_for_role_unlocked(actor_role, role_name):
                    return False, f"role admin required for role '{role_name}' (current role: {actor_role})"
                channel_user_roles = self._dynamic_roles.get("channel_user_roles") or {}
                role_map = dict(channel_user_roles.get(channel_name) or {})
                role_map[user_name] = role_name
                channel_user_roles[channel_name] = role_map
                self._dynamic_roles["channel_user_roles"] = channel_user_roles
                self._save_dynamic_roles()
                return True, f"user role set in channel {channel_name}: {user_name} -> {role_name}"
            if action_name == "unset-role":
                if not user_name:
                    return False, "missing user"
                if user_name == actor_name:
                    return False, "cannot revoke your own role with revoke/unrole; use 'renounce role'"
                if not channel_name:
                    return False, "missing channel"
                channel_user_roles = self._dynamic_roles.get("channel_user_roles") or {}
                role_map = dict(channel_user_roles.get(channel_name) or {})
                if user_name in role_map:
                    target_role = _norm(role_map.get(user_name))
                    if not self._is_role_admin_for_role_unlocked(actor_role, target_role):
                        return False, f"role admin required for role '{target_role}' (current role: {actor_role})"
                    role_map.pop(user_name, None)
                    if role_map:
                        channel_user_roles[channel_name] = role_map
                    elif channel_name in channel_user_roles:
                        channel_user_roles.pop(channel_name, None)
                    self._dynamic_roles["channel_user_roles"] = channel_user_roles
                    self._save_dynamic_roles()
                    return True, f"user role removed in channel {channel_name}: {user_name}"
                static_channel_user_roles = self._static_roles.get("channel_user_roles") or {}
                static_role_map = static_channel_user_roles.get(channel_name) or {}
                if user_name in static_role_map:
                    return False, "cannot unset static channel role; edit static roles file"
                user_roles = self._dynamic_roles.get("user_roles") or {}
                if user_name in user_roles:
                    target_role = _norm(user_roles.get(user_name))
                    if not self._is_role_admin_for_role_unlocked(actor_role, target_role):
                        return False, f"role admin required for role '{target_role}' (current role: {actor_role})"
                    user_roles.pop(user_name, None)
                    self._dynamic_roles["user_roles"] = user_roles
                    self._save_dynamic_roles()
                    return True, f"user global role removed: {user_name}"
                static_user_roles = self._static_roles.get("user_roles") or {}
                if user_name in static_user_roles:
                    return False, "cannot unset static role; edit static roles file"
                return False, f"user role not found: {user_name}"
            return False, f"unsupported action: {action_name}"

    def describe_policy(self, actor="", channel=""):
        actor_name = _norm(actor)
        channel_name = _norm(channel)
        with self._lock:
            role = self._actor_role_unlocked(actor_name, channel_name)
            policy_admin_targets = sorted(
                target
                for target in self._policy_admin_map_unlocked()
                if self._is_policy_admin_for_role_unlocked(role, target)
            )
            caps = sorted(self._capabilities.keys())
            role_admin_targets = sorted(
                target
                for target in self._role_admin_map_unlocked()
                if self._is_role_admin_for_role_unlocked(role, target)
            )
            return (
                f"role={role} capabilities={','.join(caps)} "
                f"policy_admin_targets={','.join(policy_admin_targets)} "
                f"role_admin_targets={','.join(role_admin_targets)} "
                f"default_role={_norm(self._static_roles.get('default_role'))}"
            )


_ENGINE_LOCK = threading.Lock()
_ENGINE = None


def get_engine():
    global _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is None:
            _ENGINE = CapabilityPolicyEngine()
        return _ENGINE


def reset_engine():
    global _ENGINE
    with _ENGINE_LOCK:
        _ENGINE = None
