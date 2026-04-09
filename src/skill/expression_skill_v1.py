"""Expression skill adapter."""

from capability_types.skill_v1 import SkillArgument, SkillCall, SkillDescriptor, SkillResult
from runtime.registry import register_component

from .base_skill_v1 import BaseSkillAdapterV1


_SKILLS = [
    SkillDescriptor("metta", "Execute MeTTa expression", "metta", [SkillArgument("expression", True)]),
]


@register_component(
    interface="skill",
    component_id="expression",
    api_version="1.0.0",
    description="Expression skills",
    metadata={"priority": 30},
)
class ExpressionSkillV1(BaseSkillAdapterV1):
    component_id = "expression"
    api_version = "1.0.0"

    def list_skills(self):
        return list(_SKILLS)

    def invoke(self, call, context):
        if not isinstance(call, SkillCall):
            return SkillResult(output='((send "Invalid skill call payload."))', ok=False, metadata={"fallback": True})
        ctx = dict(context or {})
        name = str(call.name or "").strip().lower()
        if name != "metta":
            return self._fallback(call, ctx)
        return self._fallback(call, ctx)
