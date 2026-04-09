import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime import orchestrator
from capability_types.authn_v1 import AuthNResult
from capability_types.authz_v1 import AuthZDecision
from runtime.registry import register_component, reset_global_registry


class RuntimeOrchestratorAuthBootstrapTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        os.environ["METTACLAW_RUNTIME_MODE"] = "registry"

        reset_global_registry()
        orchestrator.reset_runtime_state()

        self._sent = []
        self._polled = ["alice: hello"]
        self._authz_mutations = []

        test_case = self

        @register_component(
            interface="commchannel",
            component_id="bootstrap-fake-channel",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeChannel:
            component_id = "bootstrap-fake-channel"
            api_version = "1.0.0"

            def start(self):
                return True

            def stop(self):
                return True

            def poll(self):
                values = list(test_case._polled)
                test_case._polled = []
                return values

            def send(self, text):
                test_case._sent.append(str(text or ""))
                return True

        @register_component(
            interface="authn",
            component_id="bootstrap-fake-authn",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeAuthN:
            component_id = "bootstrap-fake-authn"
            api_version = "1.0.0"

            def __init__(self):
                self._registration_emitted = False

            def bootstrap(self):
                return None

            def authenticate(self, raw_msg, source_channel):
                return AuthNResult(
                    accepted_payload=str(raw_msg or ""),
                    actor="alice",
                    channel=str(source_channel or ""),
                    consumed=False,
                    authenticated=True,
                )

            def consume_registration_event(self):
                if self._registration_emitted:
                    return "", ""
                self._registration_emitted = True
                return "alice", "irc"

        @register_component(
            interface="authz",
            component_id="bootstrap-fake-authz",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeAuthZ:
            component_id = "bootstrap-fake-authz"
            api_version = "1.0.0"

            def decide(self, capability, actor="", channel="", target=""):
                return AuthZDecision(
                    capability=str(capability or ""),
                    allowed=True,
                    role="trusted-admin",
                    reason="ok",
                )

            def describe_policy(self, actor="", channel=""):
                return "ok"

            def mutate(self, actor, channel, action, role="", capability="", user=""):
                test_case._authz_mutations.append(
                    {
                        "actor": str(actor or ""),
                        "channel": str(channel or ""),
                        "action": str(action or ""),
                        "role": str(role or ""),
                        "capability": str(capability or ""),
                        "user": str(user or ""),
                    }
                )
                return True, "ok"

        os.environ["METTACLAW_COMMCHANNEL_COMPONENT"] = "bootstrap-fake-channel"
        os.environ["METTACLAW_AUTHN_COMPONENT"] = "bootstrap-fake-authn"
        os.environ["METTACLAW_AUTHZ_COMPONENT"] = "bootstrap-fake-authz"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        reset_global_registry()
        orchestrator.reset_runtime_state()

    def test_receive_and_filter_bootstraps_admin_via_authz_component(self):
        payload = orchestrator.receive_and_filter("irc")
        self.assertEqual(payload, "alice: hello")

        self.assertTrue(self._authz_mutations)
        first = self._authz_mutations[0]
        self.assertEqual(first.get("action"), "bootstrap-secret-admin")
        self.assertEqual(first.get("actor"), "alice")
        self.assertEqual(first.get("user"), "alice")
        self.assertEqual(first.get("channel"), "irc")


if __name__ == "__main__":
    unittest.main(verbosity=2)
