"""Command execution skill adapter."""

from capability_types.skill_v1 import SkillArgument, SkillCall, SkillDescriptor, SkillResult
from runtime.registry import register_component

from .base_skill_v1 import BaseSkillAdapterV1


_SKILLS = [
    SkillDescriptor("shell", "Execute shell command", "shell", [SkillArgument("command", True)]),
]


@register_component(
    interface="skill",
    component_id="execution",
    api_version="1.0.0",
    description="Execution skills",
    metadata={"priority": 30},
)
class ExecutionSkillV1(BaseSkillAdapterV1):
    component_id = "execution"
    api_version = "1.0.0"

    def list_skills(self):
        return list(_SKILLS)

    def invoke(self, call, context):
        if not isinstance(call, SkillCall):
            return SkillResult(output='((send "Invalid skill call payload."))', ok=False, metadata={"fallback": True})

        ctx = dict(context or {})
        name = str(call.name or "").strip().lower()
        args = [str(arg or "") for arg in list(call.args or [])]

        if name != "shell":
            return self._fallback(call, ctx)
        if not args:
            return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing command"})

        try:
            shell_out = self._shell_command(args[0])
        except Exception:
            return self._fallback(call, ctx)
        return SkillResult(output=str(shell_out or ""), ok=True, metadata={"skill": name})
