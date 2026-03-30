import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AppConfig:
    database_path: str
    session_ttl_seconds: int
    challenge_ttl_seconds: int
    default_subscription_days: int
    entitlement_grace_seconds: int
    execution_intent_ttl_seconds: int
    execution_intent_rate_limit_count: int = 20
    execution_intent_rate_limit_window_seconds: int = 60
    execution_enqueue_rate_limit_count: int = 30
    execution_enqueue_rate_limit_window_seconds: int = 60
    wallet_challenge_rate_limit_count: int = 30
    wallet_challenge_rate_limit_window_seconds: int = 60
    admin_shared_secret: str = ""

    @classmethod
    def from_env(cls):
        def _as_int(name, default):
            raw = os.getenv(name, str(default)).strip()
            try:
                return int(raw)
            except Exception:
                return int(default)

        return cls(
            database_path=os.getenv("OMEGACLAW_DB_PATH", ":memory:").strip() or ":memory:",
            session_ttl_seconds=_as_int("OMEGACLAW_SESSION_TTL_SECONDS", 3600),
            challenge_ttl_seconds=_as_int("OMEGACLAW_CHALLENGE_TTL_SECONDS", 300),
            default_subscription_days=_as_int("OMEGACLAW_DEFAULT_SUBSCRIPTION_DAYS", 30),
            entitlement_grace_seconds=_as_int("OMEGACLAW_ENTITLEMENT_GRACE_SECONDS", 86400),
            execution_intent_ttl_seconds=_as_int("OMEGACLAW_EXECUTION_INTENT_TTL_SECONDS", 120),
            execution_intent_rate_limit_count=_as_int("OMEGACLAW_EXECUTION_INTENT_RATE_LIMIT_COUNT", 20),
            execution_intent_rate_limit_window_seconds=_as_int(
                "OMEGACLAW_EXECUTION_INTENT_RATE_LIMIT_WINDOW_SECONDS",
                60,
            ),
            execution_enqueue_rate_limit_count=_as_int("OMEGACLAW_EXECUTION_ENQUEUE_RATE_LIMIT_COUNT", 30),
            execution_enqueue_rate_limit_window_seconds=_as_int(
                "OMEGACLAW_EXECUTION_ENQUEUE_RATE_LIMIT_WINDOW_SECONDS",
                60,
            ),
            wallet_challenge_rate_limit_count=_as_int("OMEGACLAW_WALLET_CHALLENGE_RATE_LIMIT_COUNT", 30),
            wallet_challenge_rate_limit_window_seconds=_as_int(
                "OMEGACLAW_WALLET_CHALLENGE_RATE_LIMIT_WINDOW_SECONDS",
                60,
            ),
            admin_shared_secret=os.getenv("OMEGACLAW_ADMIN_SHARED_SECRET", "").strip(),
        )
