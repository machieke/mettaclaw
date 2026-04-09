"""Shared helpers for skill adapters."""

from datetime import datetime
import os
import re
import subprocess

from capability_types.skill_v1 import SkillResult


_TS_RE = re.compile(r'^\("(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"')


class BaseSkillAdapterV1:
    def _repo_root(self):
        here = os.path.dirname(__file__)
        return os.path.abspath(os.path.join(here, "..", ".."))

    def _extract_timestamp(self, line):
        matched = _TS_RE.search(str(line or ""))
        if not matched:
            return None
        try:
            return datetime.strptime(matched.group(1), "%Y-%m-%d %H:%M:%S")
        except Exception:
            return None

    def _episodes_around(self, needle_time_str, k):
        filename = os.getenv("METTACLAW_HISTORY_PATH", os.path.join(self._repo_root(), "memory", "history.metta"))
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
