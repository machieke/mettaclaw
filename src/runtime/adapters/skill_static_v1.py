"""Skill adapter exposing a static compatibility catalog for existing skills."""

from datetime import datetime
import os
import re
import subprocess
import sys

from runtime.contracts.skill_v1 import SkillArgument, SkillCall, SkillDescriptor, SkillResult
from runtime.registry import register_component


_SKILLS = (
    SkillDescriptor("send", "Send message to active channel", "send", [SkillArgument("text", True)]),
    SkillDescriptor("search", "Search web for information", "search", [SkillArgument("query", True)]),
    SkillDescriptor("remember", "Persist memory item", "remember", [SkillArgument("text", True)]),
    SkillDescriptor("query", "Query persisted memory", "query", [SkillArgument("text", True)]),
    SkillDescriptor("episodes", "Search around timestamp in history", "episodes", [SkillArgument("timestamp", True)]),
    SkillDescriptor("pin", "Pin working-memory text", "pin", [SkillArgument("text", True)]),
    SkillDescriptor("shell", "Execute shell command", "shell", [SkillArgument("command", True)]),
    SkillDescriptor("read-file", "Read file to string", "read-file", [SkillArgument("path", True)]),
    SkillDescriptor(
        "write-file",
        "Write string to file",
        "write-file",
        [SkillArgument("path", True), SkillArgument("content", True)],
    ),
    SkillDescriptor(
        "append-file",
        "Append line to file",
        "append-file",
        [SkillArgument("path", True), SkillArgument("content", True)],
    ),
    SkillDescriptor("policy-show", "Show effective policy", "policy-show", []),
    SkillDescriptor("policy-allow", "Allow role capability", "policy-allow", [SkillArgument("role"), SkillArgument("capability")]),
    SkillDescriptor("policy-deny", "Deny role capability", "policy-deny", [SkillArgument("role"), SkillArgument("capability")]),
    SkillDescriptor("policy-unallow", "Remove dynamic allow", "policy-unallow", [SkillArgument("role"), SkillArgument("capability")]),
    SkillDescriptor("policy-undeny", "Remove dynamic deny", "policy-undeny", [SkillArgument("role"), SkillArgument("capability")]),
    SkillDescriptor("policy-set-role", "Set role for user", "policy-set-role", [SkillArgument("user"), SkillArgument("role")]),
    SkillDescriptor("policy-unset-role", "Unset role for user", "policy-unset-role", [SkillArgument("user")]),
    SkillDescriptor(
        "policy-set-role-admin",
        "Set role-admin grant",
        "policy-set-role-admin",
        [SkillArgument("target_role"), SkillArgument("admin_role")],
    ),
    SkillDescriptor(
        "policy-unset-role-admin",
        "Unset role-admin grant",
        "policy-unset-role-admin",
        [SkillArgument("target_role"), SkillArgument("admin_role")],
    ),
    SkillDescriptor(
        "policy-set-policy-admin",
        "Set policy-admin grant",
        "policy-set-policy-admin",
        [SkillArgument("target_role"), SkillArgument("admin_role")],
    ),
    SkillDescriptor(
        "policy-unset-policy-admin",
        "Unset policy-admin grant",
        "policy-unset-policy-admin",
        [SkillArgument("target_role"), SkillArgument("admin_role")],
    ),
    SkillDescriptor("policy-renounce-role", "Renounce own role", "policy-renounce-role", []),
    SkillDescriptor("metta", "Execute MeTTa expression", "metta", [SkillArgument("expression", True)]),
)
_TS_RE = re.compile(r'^\("(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"')


@register_component(
    interface="skill",
    component_id="static-compat",
    api_version="1.0.0",
    description="Static compatibility skill catalog for migration",
    metadata={"priority": 5},
)
class StaticSkillCatalogV1:
    component_id = "static-compat"
    api_version = "1.0.0"

    def list_skills(self):
        return list(_SKILLS)

    def _repo_root(self):
        here = os.path.dirname(__file__)
        return os.path.abspath(os.path.join(here, "..", "..", ".."))

    def _import_optional_module(self, module_name):
        try:
            return __import__(module_name)
        except Exception:
            repo_root = self._repo_root()
            channels_dir = os.path.join(repo_root, "channels")
            src_dir = os.path.join(repo_root, "src")
            for path in (channels_dir, src_dir, repo_root):
                if path and path not in sys.path:
                    sys.path.append(path)
            try:
                return __import__(module_name)
            except Exception:
                return None

    def _search_text(self, query_text):
        module = self._import_optional_module("websearch")
        if module is None or not hasattr(module, "search"):
            return ""
        return str(module.search(str(query_text or "")) or "")

    def _extract_timestamp(self, line):
        matched = _TS_RE.search(str(line or ""))
        if not matched:
            return None
        try:
            return datetime.strptime(matched.group(1), "%Y-%m-%d %H:%M:%S")
        except Exception:
            return None

    def _episodes_around(self, needle_time_str, k):
        filename = os.getenv("METTACLAW_HISTORY_PATH", "repos/mettaclaw/memory/history.metta")
        try:
            target = datetime.strptime(str(needle_time_str or ""), "%Y-%m-%d %H:%M:%S")
        except Exception:
            return ""

        best_lineno = None
        best_diff = None
        buffer = []
        best_idx = None

        try:
            with open(filename, "r", encoding="utf-8", errors="replace") as handle:
                for lineno, line in enumerate(handle, 1):
                    buffer.append((lineno, line))
                    ts = self._extract_timestamp(line)
                    if ts is None:
                        continue
                    diff = abs((ts - target).total_seconds())
                    if best_diff is None or diff < best_diff:
                        best_diff = diff
                        best_lineno = lineno
                        best_idx = len(buffer) - 1
        except Exception:
            return ""

        if best_lineno is None or best_idx is None:
            return ""

        try:
            radius = int(str(k).strip())
        except Exception:
            radius = 20
        if radius < 0:
            radius = 0

        start = max(0, best_idx - radius)
        end = min(len(buffer), best_idx + radius + 1)
        out = ""
        for lineno, line in buffer[start:end]:
            out += f"{lineno}:{line}"
        return out

    def _read_file_text(self, file_path):
        path = str(file_path or "").strip()
        if not path:
            return ""
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                return str(handle.read() or "")
        except Exception:
            return ""

    def _shell_command(self, command_text):
        text = str(command_text or "").strip()
        if not text:
            return ""
        try:
            completed = subprocess.run(
                ["sh", "-c", text],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=10,
            )
            return str(completed.stdout or "")
        except subprocess.TimeoutExpired:
            return "timeout_error"
        except Exception:
            return ""

    def _write_file_text(self, file_path, content, append=False):
        path = str(file_path or "").strip()
        if not path:
            return False
        if append and not os.path.exists(path):
            return False
        mode = "a" if append else "w"
        try:
            with open(path, mode, encoding="utf-8", errors="replace") as handle:
                handle.write(str(content or ""))
                if append:
                    handle.write("\n")
            return True
        except Exception:
            return False

    def _orchestrator(self):
        from runtime import orchestrator as runtime_orchestrator

        return runtime_orchestrator

    def _fallback(self, call, context):
        return SkillResult(
            output="",
            ok=False,
            metadata={
                "fallback": True,
                "skill": str(getattr(call, "name", "") or ""),
                "args": list(getattr(call, "args", []) or []),
                "context_keys": sorted((context or {}).keys()),
            },
        )

    def _invoke_policy_mutation(self, orchestrator, name, args, user_msg):
        role = ""
        capability = ""
        user = ""
        action = ""

        if name in {"policy-allow", "policy-deny", "policy-unallow", "policy-undeny"}:
            action = name.split("-", 1)[1]
            role = str(args[0] or "") if len(args) >= 1 else ""
            capability = str(args[1] or "") if len(args) >= 2 else ""
        elif name == "policy-set-role":
            action = "set-role"
            user = str(args[0] or "") if len(args) >= 1 else ""
            role = str(args[1] or "") if len(args) >= 2 else ""
        elif name == "policy-unset-role":
            action = "unset-role"
            user = str(args[0] or "") if len(args) >= 1 else ""
        elif name in {
            "policy-set-role-admin",
            "policy-unset-role-admin",
            "policy-set-policy-admin",
            "policy-unset-policy-admin",
        }:
            action = name[len("policy-") :]
            role = str(args[0] or "") if len(args) >= 1 else ""
            capability = str(args[1] or "") if len(args) >= 2 else ""
        elif name == "policy-renounce-role":
            action = "renounce-role"
        else:
            return None

        return orchestrator.policy_mutate(
            action=action,
            role=role,
            capability=capability,
            user=user,
            user_msg=user_msg,
        )

    def invoke(self, call, context):
        if not isinstance(call, SkillCall):
            return SkillResult(output='((send "Invalid skill call payload."))', ok=False, metadata={"fallback": True})

        ctx = dict(context or {})
        name = str(call.name or "").strip().lower()
        args = [str(arg or "") for arg in list(call.args or [])]
        source_channel = str(ctx.get("source_channel", "") or "")
        user_msg = str(ctx.get("user_msg", "") or "")
        orchestrator = self._orchestrator()

        if name == "send":
            sent = orchestrator.send_message(args[0] if args else "", source_channel=source_channel)
            if sent is None:
                return self._fallback(call, ctx)
            return SkillResult(output=str(bool(sent)), ok=bool(sent), metadata={"skill": name})

        if name == "query":
            if not args:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing query text"})
            k = 20
            if len(args) >= 2:
                try:
                    parsed_k = int(str(args[1]).strip())
                    if parsed_k > 0:
                        k = parsed_k
                except Exception:
                    pass
            queried = orchestrator.memory_query(args[0], k=k)
            if queried is None:
                return self._fallback(call, ctx)
            return SkillResult(output=str(queried or ""), ok=True, metadata={"skill": name})

        if name == "search":
            if not args:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing query"})
            try:
                searched = self._search_text(args[0])
            except Exception:
                return self._fallback(call, ctx)
            return SkillResult(output=str(searched or ""), ok=True, metadata={"skill": name})

        if name == "episodes":
            if not args:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing timestamp"})
            radius = 20
            if len(args) >= 2:
                try:
                    parsed_radius = int(str(args[1]).strip())
                    if parsed_radius >= 0:
                        radius = parsed_radius
                except Exception:
                    pass
            try:
                episodes = self._episodes_around(args[0], radius)
            except Exception:
                return self._fallback(call, ctx)
            return SkillResult(output=str(episodes or ""), ok=True, metadata={"skill": name})

        if name == "remember":
            if not args:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing text"})
            time_text = args[1] if len(args) >= 2 else str(ctx.get("time_text", "") or "")
            if not time_text:
                time_text = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
            remembered = orchestrator.memory_remember(args[0], time_text=time_text)
            if remembered is None:
                return self._fallback(call, ctx)
            return SkillResult(output=str(remembered or ""), ok=True, metadata={"skill": name})

        if name == "read-file":
            if not args:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing path"})
            try:
                content = self._read_file_text(args[0])
            except Exception:
                return self._fallback(call, ctx)
            return SkillResult(output=str(content or ""), ok=True, metadata={"skill": name})

        if name == "shell":
            if not args:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing command"})
            try:
                shell_out = self._shell_command(args[0])
            except Exception:
                return self._fallback(call, ctx)
            return SkillResult(output=str(shell_out or ""), ok=True, metadata={"skill": name})

        if name == "write-file":
            if len(args) < 2:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing path/content"})
            try:
                ok = self._write_file_text(args[0], args[1], append=False)
            except Exception:
                return self._fallback(call, ctx)
            return SkillResult(output=str(bool(ok)), ok=bool(ok), metadata={"skill": name})

        if name == "append-file":
            if len(args) < 2:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing path/content"})
            try:
                ok = self._write_file_text(args[0], args[1], append=True)
            except Exception:
                return self._fallback(call, ctx)
            return SkillResult(output=str(bool(ok)), ok=bool(ok), metadata={"skill": name})

        if name == "policy-show":
            shown = orchestrator.policy_show(user_msg=user_msg)
            if shown is None:
                return self._fallback(call, ctx)
            return SkillResult(output=str(shown or ""), ok=True, metadata={"skill": name})

        if name.startswith("policy-"):
            mutated = self._invoke_policy_mutation(orchestrator, name, args, user_msg=user_msg)
            if mutated is None:
                return self._fallback(call, ctx)
            return SkillResult(output=str(mutated or ""), ok=True, metadata={"skill": name})

        return self._fallback(call, ctx)
