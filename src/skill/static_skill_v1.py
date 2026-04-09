"""Compatibility aggregate over split skill adapters (non-registered)."""

from capability_types.skill_v1 import SkillCall, SkillResult

from .execution_skill_v1 import ExecutionSkillV1
from .expression_skill_v1 import ExpressionSkillV1
from .filesystem_skill_v1 import FilesystemSkillV1
from .memory_skill_v1 import MemorySkillV1
from .messaging_skill_v1 import MessagingSkillV1
from .searching_skill_v1 import SearchingSkillV1


class StaticSkillCatalogV1:
    """Compatibility wrapper preserving old class import path."""

    component_id = "static-compat"
    api_version = "1.0.0"

    def __init__(self):
        self._memory_helper = MemorySkillV1()
        self._execution_helper = ExecutionSkillV1()
        self._filesystem_helper = FilesystemSkillV1()
        self._providers = [
            MessagingSkillV1(),
            SearchingSkillV1(),
            MemorySkillV1(),
            ExecutionSkillV1(),
            FilesystemSkillV1(),
            ExpressionSkillV1(),
        ]
        self._provider_map = {
            str(getattr(provider, "component_id", "") or "").strip().lower(): provider for provider in self._providers
        }

    def _orchestrator(self):
        from runtime import orchestrator as runtime_orchestrator

        return runtime_orchestrator

    def _episodes_around(self, needle_time_str, k):
        return self._memory_helper._episodes_around(needle_time_str, k)

    def _shell_command(self, command_text):
        return self._execution_helper._shell_command(command_text)

    def _read_file_text(self, file_path):
        return self._filesystem_helper._read_file_text(file_path)

    def _write_file_text(self, file_path, content, append=False):
        return self._filesystem_helper._write_file_text(file_path, content, append=append)

    def _wire_provider(self, provider):
        for helper_name in (
            "_orchestrator",
            "_episodes_around",
            "_shell_command",
            "_read_file_text",
            "_write_file_text",
        ):
            if hasattr(provider, helper_name):
                setattr(provider, helper_name, getattr(self, helper_name))

    def list_skills(self):
        out = []
        seen = set()
        for provider in self._providers:
            try:
                listed = list(provider.list_skills() or [])
            except Exception:
                continue
            for item in listed:
                name = str(getattr(item, "name", "") or "").strip().lower()
                if not name or name in seen:
                    continue
                seen.add(name)
                out.append(item)
        return out

    def invoke(self, call, context):
        if not isinstance(call, SkillCall):
            return SkillResult(output='((send "Invalid skill call payload."))', ok=False, metadata={"fallback": True})

        name = str(getattr(call, "name", "") or "").strip().lower()
        for provider in self._providers:
            try:
                listed = list(provider.list_skills() or [])
            except Exception:
                continue
            for item in listed:
                item_name = str(getattr(item, "name", "") or "").strip().lower()
                if item_name == name:
                    try:
                        self._wire_provider(provider)
                        return provider.invoke(call, context)
                    except Exception:
                        break

        metadata = {
            "fallback": True,
            "skill": str(getattr(call, "name", "") or ""),
            "args": list(getattr(call, "args", []) or []),
            "context_keys": sorted((dict(context or {})).keys()),
        }
        return SkillResult(output="", ok=False, metadata=metadata)
