import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime import orchestrator
from capability_types.skill_v1 import SkillCall, SkillDescriptor, SkillResult
from runtime.registry import register_component, reset_global_registry


class RuntimeOrchestratorMultiSkillProvidersTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        os.environ["METTACLAW_RUNTIME_MODE"] = "registry"
        os.environ.pop("METTACLAW_SKILL_COMPONENT", None)

        reset_global_registry()
        orchestrator.reset_runtime_state()

        @register_component(
            interface="skill",
            component_id="alpha-provider",
            api_version="1.0.0",
            metadata={"priority": 200},
        )
        class AlphaProvider:
            component_id = "alpha-provider"
            api_version = "1.0.0"

            def list_skills(self):
                return [
                    SkillDescriptor(
                        name="alpha",
                        description="alpha skill",
                        required_capability="",
                        args=[],
                    )
                ]

            def invoke(self, call, context):
                if str(getattr(call, "name", "") or "").strip().lower() == "alpha":
                    return SkillResult(output="alpha-out", ok=True)
                return SkillResult(output="", ok=False, metadata={"fallback": True})

        @register_component(
            interface="skill",
            component_id="beta-provider",
            api_version="1.0.0",
            metadata={"priority": 190},
        )
        class BetaProvider:
            component_id = "beta-provider"
            api_version = "1.0.0"

            def list_skills(self):
                return [
                    SkillDescriptor(
                        name="beta",
                        description="beta skill",
                        required_capability="",
                        args=[],
                    )
                ]

            def invoke(self, call, context):
                if str(getattr(call, "name", "") or "").strip().lower() == "beta":
                    return SkillResult(output="beta-out", ok=True)
                return SkillResult(output="", ok=False, metadata={"fallback": True})

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        reset_global_registry()
        orchestrator.reset_runtime_state()

    def test_execute_skill_command_routes_across_multiple_skill_components(self):
        alpha = orchestrator.execute_skill_command("(alpha)", user_msg="alice: alpha", source_channel="irc")
        beta = orchestrator.execute_skill_command("(beta)", user_msg="alice: beta", source_channel="irc")

        self.assertEqual(alpha, "alpha-out")
        self.assertEqual(beta, "beta-out")

    def test_get_skills_text_contains_skills_from_multiple_components(self):
        rendered = orchestrator.get_skills_text() or ""
        self.assertIn("- alpha", rendered)
        self.assertIn("- beta", rendered)


if __name__ == "__main__":
    unittest.main(verbosity=2)
