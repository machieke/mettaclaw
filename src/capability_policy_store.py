"""Persistence/parsing layer for capability policy roles and rules in MeTTa files."""

import json
import os
import shlex


_DEFAULT_STATIC_ROLES = {
    "default_role": "untrusted/public",
    "user_roles": {},
    "channel_roles": {},
    "channel_user_roles": {},
    "role_admin_roles": {
        "*": ["trusted-admin"],
    },
}

_DEFAULT_STATIC_POLICIES = {
    "role_capabilities": {
        "trusted-admin": ["*"],
        "trusted-user": [
            "send",
            "query",
            "remember",
            "pin",
            "search",
            "list-models",
            "current-model",
            "list-channels",
            "show-current-channel",
        ],
        "untrusted/public": [
            "send",
            "query",
        ],
    },
    "always_denied": [],
    "policy_admin_roles": {
        "*": ["trusted-admin"],
    },
}

_DEFAULT_DYNAMIC_ROLES = {
    "user_roles": {},
    "channel_user_roles": {},
    "role_admin_roles": {},
}

_DEFAULT_DYNAMIC_POLICIES = {
    "allow": {},
    "deny": {},
    "policy_admin_roles": {},
}


def _norm(value):
    return str(value or "").strip().lower()


class PolicyStore:
    def __init__(self):
        self._project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    def _configured_path(self, env_var, default_name):
        configured = str(os.getenv(env_var, "") or "").strip()
        if configured:
            return configured
        return os.path.join(self._project_root, "memory", default_name)

    def _static_roles_path(self):
        return self._configured_path("CAPABILITY_STATIC_ROLES_PATH", "capability_roles_static.metta")

    def _dynamic_roles_path(self):
        return self._configured_path("CAPABILITY_DYNAMIC_ROLES_PATH", "capability_roles_dynamic.metta")

    def _static_policies_path(self):
        return self._configured_path("CAPABILITY_STATIC_POLICIES_PATH", "capability_policies_static.metta")

    def _dynamic_policies_path(self):
        return self._configured_path("CAPABILITY_DYNAMIC_POLICIES_PATH", "capability_policies_dynamic.metta")

    def _deepcopy_value(self, value):
        return json.loads(json.dumps(value))

    def _metta_quote(self, value):
        return json.dumps(str(value or ""), ensure_ascii=False)

    def _parse_metta_forms(self, text):
        forms = []
        for raw_line in str(text or "").splitlines():
            line = str(raw_line or "").strip()
            if not line or line.startswith(";") or line.startswith("#"):
                continue
            if not (line.startswith("(") and line.endswith(")")):
                continue
            inner = line[1:-1].strip()
            if not inner:
                continue
            try:
                parts = shlex.split(inner, posix=True)
            except Exception:
                continue
            if not parts:
                continue
            forms.append((_norm(parts[0]), [str(x or "").strip() for x in parts[1:]]))
        return forms

    def _append_mapping_list(self, mapping, key, value):
        key_text = str(key or "").strip()
        value_text = str(value or "").strip()
        if not key_text or not value_text:
            return
        mapping.setdefault(key_text, []).append(value_text)

    def _parse_roles_metta(self, text):
        payload = {
            "user_roles": {},
            "channel_roles": {},
            "channel_user_roles": {},
            "role_admin_roles": {},
        }
        for head, args in self._parse_metta_forms(text):
            if head == "default-role" and len(args) >= 1:
                payload["default_role"] = args[0]
                continue
            if head == "user-role" and len(args) >= 2:
                payload["user_roles"][args[0]] = args[1]
                continue
            if head == "channel-role" and len(args) >= 2:
                payload["channel_roles"][args[0]] = args[1]
                continue
            if head == "channel-user-role" and len(args) >= 3:
                channel_name, user_name, role_name = args[:3]
                channel_map = payload["channel_user_roles"].setdefault(channel_name, {})
                channel_map[user_name] = role_name
                continue
            if head == "role-admin" and len(args) >= 2:
                self._append_mapping_list(payload["role_admin_roles"], args[0], args[1])
                continue
        return payload

    def _parse_policies_metta(self, text):
        payload = {
            "role_capabilities": {},
            "always_denied": [],
            "policy_admin_roles": {},
            "allow": {},
            "deny": {},
        }
        for head, args in self._parse_metta_forms(text):
            if head == "role-capability" and len(args) >= 2:
                self._append_mapping_list(payload["role_capabilities"], args[0], args[1])
                continue
            if head == "always-denied" and len(args) >= 1:
                payload["always_denied"].append(args[0])
                continue
            if head == "policy-admin" and len(args) >= 2:
                self._append_mapping_list(payload["policy_admin_roles"], args[0], args[1])
                continue
            if head == "allow" and len(args) >= 2:
                self._append_mapping_list(payload["allow"], args[0], args[1])
                continue
            if head == "deny" and len(args) >= 2:
                self._append_mapping_list(payload["deny"], args[0], args[1])
                continue
        return payload

    def _serialize_roles_metta(self, payload):
        lines = ["; capability roles"]
        default_role = str((payload or {}).get("default_role") or "").strip()
        if default_role:
            lines.append(f"(default-role {self._metta_quote(default_role)})")
        for user, role in sorted(((payload or {}).get("user_roles") or {}).items()):
            lines.append(f"(user-role {self._metta_quote(user)} {self._metta_quote(role)})")
        for channel, role in sorted(((payload or {}).get("channel_roles") or {}).items()):
            lines.append(f"(channel-role {self._metta_quote(channel)} {self._metta_quote(role)})")
        channel_user_roles = (payload or {}).get("channel_user_roles") or {}
        for channel, users in sorted(channel_user_roles.items()):
            for user, role in sorted((users or {}).items()):
                lines.append(
                    f"(channel-user-role {self._metta_quote(channel)} {self._metta_quote(user)} {self._metta_quote(role)})"
                )
        for target_role, admin_roles in sorted(((payload or {}).get("role_admin_roles") or {}).items()):
            for admin_role in sorted(admin_roles or []):
                lines.append(f"(role-admin {self._metta_quote(target_role)} {self._metta_quote(admin_role)})")
        return "\n".join(lines).rstrip() + "\n"

    def _serialize_policies_metta(self, payload):
        lines = ["; capability policies"]
        for role, capabilities in sorted(((payload or {}).get("role_capabilities") or {}).items()):
            for capability in sorted(capabilities or []):
                lines.append(f"(role-capability {self._metta_quote(role)} {self._metta_quote(capability)})")
        for capability in sorted((payload or {}).get("always_denied") or []):
            lines.append(f"(always-denied {self._metta_quote(capability)})")
        for target_role, admin_roles in sorted(((payload or {}).get("policy_admin_roles") or {}).items()):
            for admin_role in sorted(admin_roles or []):
                lines.append(f"(policy-admin {self._metta_quote(target_role)} {self._metta_quote(admin_role)})")
        for role, capabilities in sorted(((payload or {}).get("allow") or {}).items()):
            for capability in sorted(capabilities or []):
                lines.append(f"(allow {self._metta_quote(role)} {self._metta_quote(capability)})")
        for role, capabilities in sorted(((payload or {}).get("deny") or {}).items()):
            for capability in sorted(capabilities or []):
                lines.append(f"(deny {self._metta_quote(role)} {self._metta_quote(capability)})")
        return "\n".join(lines).rstrip() + "\n"

    def _load_policy_or_default(self, paths, default_value, metta_parser):
        for candidate in paths:
            if not candidate:
                continue
            try:
                with open(candidate, "r", encoding="utf-8") as handle:
                    text = handle.read()
            except Exception:
                continue

            stripped = str(text or "").lstrip()
            if not stripped:
                continue
            if stripped.startswith("{"):
                continue
            if not self._parse_metta_forms(text):
                continue
            try:
                parsed = metta_parser(text)
            except Exception:
                continue
            if isinstance(parsed, dict):
                return parsed
        return self._deepcopy_value(default_value)

    def _write_policy(self, path, payload, metta_serializer):
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(metta_serializer(payload))
        os.replace(tmp, path)

    def _normalize_list(self, values):
        if values is None:
            return []
        if isinstance(values, (list, tuple, set)):
            source = values
        else:
            source = [values]
        return sorted({_norm(item) for item in source if _norm(item)})

    def _normalize_user_roles(self, mapping):
        if not isinstance(mapping, dict):
            return {}
        user_roles = {}
        for user, role in (mapping or {}).items():
            user_name = _norm(user)
            role_name = _norm(role)
            if user_name and role_name:
                user_roles[user_name] = role_name
        return user_roles

    def _normalize_channel_user_roles(self, mapping):
        if not isinstance(mapping, dict):
            return {}
        channel_user_roles = {}
        for channel, users in mapping.items():
            channel_name = _norm(channel)
            if not channel_name:
                continue
            normalized_users = self._normalize_user_roles(users or {})
            if normalized_users:
                channel_user_roles[channel_name] = normalized_users
        return channel_user_roles

    def _normalize_role_list_map(self, mapping):
        if not isinstance(mapping, dict):
            return {}
        out = {}
        for role, items in (mapping or {}).items():
            role_name = _norm(role)
            if not role_name:
                continue
            values = self._normalize_list(items)
            if values:
                out[role_name] = values
        return out

    def _normalize_policy_admin_map(self, mapping):
        if isinstance(mapping, dict):
            return self._normalize_role_list_map(mapping)
        wildcard_admins = self._normalize_list(mapping)
        if wildcard_admins:
            return {"*": wildcard_admins}
        return {}

    def _normalize_static_roles(self, payload):
        data = json.loads(json.dumps(_DEFAULT_STATIC_ROLES))
        if isinstance(payload, dict):
            for key in ("default_role", "user_roles", "channel_roles", "channel_user_roles", "role_admin_roles"):
                if key in payload and payload[key] is not None:
                    data[key] = payload[key]
        data["default_role"] = _norm(data.get("default_role")) or "untrusted/public"
        data["user_roles"] = self._normalize_user_roles(data.get("user_roles") or {})
        data["channel_roles"] = self._normalize_user_roles(data.get("channel_roles") or {})
        data["channel_user_roles"] = self._normalize_channel_user_roles(data.get("channel_user_roles") or {})
        data["role_admin_roles"] = self._normalize_role_list_map(data.get("role_admin_roles") or {})
        return data

    def _normalize_dynamic_roles(self, payload):
        data = json.loads(json.dumps(_DEFAULT_DYNAMIC_ROLES))
        if isinstance(payload, dict):
            for key in ("user_roles", "channel_user_roles", "role_admin_roles"):
                if key in payload and payload[key] is not None:
                    data[key] = payload[key]
        data["user_roles"] = self._normalize_user_roles(data.get("user_roles") or {})
        data["channel_user_roles"] = self._normalize_channel_user_roles(data.get("channel_user_roles") or {})
        data["role_admin_roles"] = self._normalize_role_list_map(data.get("role_admin_roles") or {})
        return data

    def _normalize_static_policies(self, payload):
        data = json.loads(json.dumps(_DEFAULT_STATIC_POLICIES))
        if isinstance(payload, dict):
            for key in ("role_capabilities", "always_denied", "policy_admin_roles"):
                if key in payload and payload[key] is not None:
                    data[key] = payload[key]
        data["role_capabilities"] = self._normalize_role_list_map(data.get("role_capabilities") or {})
        data["always_denied"] = self._normalize_list(data.get("always_denied") or [])
        data["policy_admin_roles"] = self._normalize_policy_admin_map(data.get("policy_admin_roles"))
        return data

    def _normalize_dynamic_policies(self, payload):
        data = json.loads(json.dumps(_DEFAULT_DYNAMIC_POLICIES))
        if isinstance(payload, dict):
            for key in ("allow", "deny", "policy_admin_roles"):
                if key in payload and payload[key] is not None:
                    data[key] = payload[key]
        data["allow"] = self._normalize_role_list_map(data.get("allow") or {})
        data["deny"] = self._normalize_role_list_map(data.get("deny") or {})
        data["policy_admin_roles"] = self._normalize_policy_admin_map(data.get("policy_admin_roles"))
        return data

    def load_policies(self):
        static_roles_path = self._static_roles_path()
        dynamic_roles_path = self._dynamic_roles_path()
        static_policies_path = self._static_policies_path()
        dynamic_policies_path = self._dynamic_policies_path()

        static_roles_raw = self._load_policy_or_default(
            [static_roles_path],
            _DEFAULT_STATIC_ROLES,
            self._parse_roles_metta,
        )
        dynamic_roles_raw = self._load_policy_or_default(
            [dynamic_roles_path],
            _DEFAULT_DYNAMIC_ROLES,
            self._parse_roles_metta,
        )
        static_policies_raw = self._load_policy_or_default(
            [static_policies_path],
            _DEFAULT_STATIC_POLICIES,
            self._parse_policies_metta,
        )
        dynamic_policies_raw = self._load_policy_or_default(
            [dynamic_policies_path],
            _DEFAULT_DYNAMIC_POLICIES,
            self._parse_policies_metta,
        )

        static_roles = self._normalize_static_roles(static_roles_raw)
        dynamic_roles = self._normalize_dynamic_roles(dynamic_roles_raw)
        static_policies = self._normalize_static_policies(static_policies_raw)
        dynamic_policies = self._normalize_dynamic_policies(dynamic_policies_raw)

        for path, payload, serializer in (
            (static_roles_path, static_roles, self._serialize_roles_metta),
            (dynamic_roles_path, dynamic_roles, self._serialize_roles_metta),
            (static_policies_path, static_policies, self._serialize_policies_metta),
            (dynamic_policies_path, dynamic_policies, self._serialize_policies_metta),
        ):
            try:
                self._write_policy(path, payload, serializer)
            except Exception:
                pass

        return static_roles, dynamic_roles, static_policies, dynamic_policies

    def save_dynamic_roles(self, payload):
        self._write_policy(self._dynamic_roles_path(), payload, self._serialize_roles_metta)

    def save_dynamic_policies(self, payload):
        self._write_policy(self._dynamic_policies_path(), payload, self._serialize_policies_metta)
