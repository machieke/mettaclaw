"""Messaging skill adapter."""

from capability_types.skill_v1 import SkillArgument, SkillCall, SkillDescriptor, SkillResult
from runtime.registry import register_component

from .base_skill_v1 import BaseSkillAdapterV1


_SKILLS = [
    SkillDescriptor("send", "Send message to active channel", "send", [SkillArgument("text", True)]),
]


@register_component(
    interface="skill",
    component_id="messaging",
    api_version="1.0.0",
    description="Messaging skills",
    metadata={"priority": 30},
)
class MessagingSkillV1(BaseSkillAdapterV1):
    component_id = "messaging"
    api_version = "1.0.0"

    def list_skills(self):
        return list(_SKILLS)

    def invoke(self, call, context):
        if not isinstance(call, SkillCall):
            return SkillResult(output='((send "Invalid skill call payload."))', ok=False, metadata={"fallback": True})

        ctx = dict(context or {})
        name = str(call.name or "").strip().lower()
        args = [str(arg or "") for arg in list(call.args or [])]
        source_channel = str(ctx.get("source_channel", "") or "")

        if name != "send":
            return self._fallback(call, ctx)

        orchestrator = self._orchestrator()
        sent = orchestrator.send_message(args[0] if args else "", source_channel=source_channel)
        if sent is None:
            return self._fallback(call, ctx)
        return SkillResult(output=str(bool(sent)), ok=bool(sent), metadata={"skill": name})
