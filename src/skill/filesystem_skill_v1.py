"""Filesystem skill adapter."""

from capability_types.skill_v1 import SkillArgument, SkillCall, SkillDescriptor, SkillResult
from runtime.registry import register_component

from .base_skill_v1 import BaseSkillAdapterV1


_SKILLS = [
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
]


@register_component(
    interface="skill",
    component_id="filesystem",
    api_version="1.0.0",
    description="Filesystem skills",
    metadata={"priority": 30},
)
class FilesystemSkillV1(BaseSkillAdapterV1):
    component_id = "filesystem"
    api_version = "1.0.0"

    def list_skills(self):
        return list(_SKILLS)

    def invoke(self, call, context):
        if not isinstance(call, SkillCall):
            return SkillResult(output='((send "Invalid skill call payload."))', ok=False, metadata={"fallback": True})

        ctx = dict(context or {})
        name = str(call.name or "").strip().lower()
        args = [str(arg or "") for arg in list(call.args or [])]

        if name == "read-file":
            if not args:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing path"})
            try:
                content = self._read_file_text(args[0])
            except Exception:
                return self._fallback(call, ctx)
            return SkillResult(output=str(content or ""), ok=True, metadata={"skill": name})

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

        return self._fallback(call, ctx)
