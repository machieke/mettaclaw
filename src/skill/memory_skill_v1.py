"""Memory skills adapter."""

from datetime import datetime

from capability_types.skill_v1 import SkillArgument, SkillCall, SkillDescriptor, SkillResult
from runtime.registry import register_component

from .base_skill_v1 import BaseSkillAdapterV1


_SKILLS = [
    SkillDescriptor("remember", "Persist memory item", "remember", [SkillArgument("text", True)]),
    SkillDescriptor("query", "Query persisted memory", "query", [SkillArgument("text", True)]),
    SkillDescriptor("episodes", "Search around timestamp in history", "episodes", [SkillArgument("timestamp", True)]),
    SkillDescriptor("pin", "Pin working-memory text", "pin", [SkillArgument("text", True)]),
]


@register_component(
    interface="skill",
    component_id="memory",
    api_version="1.0.0",
    description="Memory skills",
    metadata={"priority": 30},
)
class MemorySkillV1(BaseSkillAdapterV1):
    component_id = "memory"
    api_version = "1.0.0"

    def list_skills(self):
        return list(_SKILLS)

    def invoke(self, call, context):
        if not isinstance(call, SkillCall):
            return SkillResult(output='((send "Invalid skill call payload."))', ok=False, metadata={"fallback": True})

        ctx = dict(context or {})
        name = str(call.name or "").strip().lower()
        args = [str(arg or "") for arg in list(call.args or [])]
        orchestrator = self._orchestrator()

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

        if name in {"remember", "pin"}:
            if not args:
                return SkillResult(output="", ok=False, metadata={"skill": name, "error": "missing text"})
            time_text = args[1] if len(args) >= 2 else str(ctx.get("time_text", "") or "")
            if not time_text:
                time_text = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
            remembered = orchestrator.memory_remember(args[0], time_text=time_text)
            if remembered is None:
                return self._fallback(call, ctx)
            return SkillResult(output=str(remembered or ""), ok=True, metadata={"skill": name})

        return self._fallback(call, ctx)
