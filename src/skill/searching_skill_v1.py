"""Search skill adapter."""

from capability_types.skill_v1 import SkillArgument, SkillCall, SkillDescriptor, SkillResult
from runtime.registry import register_component

from .base_skill_v1 import BaseSkillAdapterV1


_SKILLS = [
    SkillDescriptor("search", "Search web for information", "search", [SkillArgument("query", True)]),
]


@register_component(
    interface="skill",
    component_id="searching",
    api_version="1.0.0",
    description="Search skills",
    metadata={"priority": 30},
)
class SearchingSkillV1(BaseSkillAdapterV1):
    component_id = "searching"
    api_version = "1.0.0"

    def list_skills(self):
        return list(_SKILLS)

    def invoke(self, call, context):
        if not isinstance(call, SkillCall):
            return SkillResult(output='((send "Invalid skill call payload."))', ok=False, metadata={"fallback": True})

        ctx = dict(context or {})
        name = str(call.name or "").strip().lower()
        args = [str(arg or "") for arg in list(call.args or [])]

        if name != "search":
            return self._fallback(call, ctx)
        if not args:
            return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing query"})

        max_results = 10
        if len(args) >= 2:
            try:
                parsed = int(str(args[1]).strip())
                if parsed > 0:
                    max_results = parsed
            except Exception:
                pass

        orchestrator = self._orchestrator()
        searched = orchestrator.search(args[0], max_results=max_results)
        if searched is None:
            return self._fallback(call, ctx)
        return SkillResult(output=str(searched or ""), ok=True, metadata={"skill": name})
