import sqlite3
from threading import RLock
from typing import Iterable, Sequence


MIGRATIONS = (
    (
        "0001_base",
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            created_at INTEGER NOT NULL,
            status TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS wallets (
            wallet_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            address TEXT NOT NULL UNIQUE,
            created_at INTEGER NOT NULL,
            verified_at INTEGER,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );

        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            wallet_address TEXT NOT NULL,
            issued_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );

        CREATE TABLE IF NOT EXISTS wallet_challenges (
            challenge_id TEXT PRIMARY KEY,
            wallet_address TEXT NOT NULL,
            challenge TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            consumed_at INTEGER
        );

        CREATE TABLE IF NOT EXISTS subscription_plans (
            plan_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            tier TEXT NOT NULL,
            price_asi TEXT NOT NULL,
            period_days INTEGER NOT NULL,
            signal_delay_seconds INTEGER NOT NULL,
            features_json TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS subscription_events (
            event_id TEXT PRIMARY KEY,
            wallet_address TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            tx_hash TEXT NOT NULL,
            timestamp INTEGER NOT NULL,
            metadata_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS subscription_entitlements (
            entitlement_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            wallet_address TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            tier TEXT NOT NULL,
            status TEXT NOT NULL,
            starts_at INTEGER NOT NULL,
            ends_at INTEGER NOT NULL,
            source_event_id TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(user_id),
            FOREIGN KEY (source_event_id) REFERENCES subscription_events(event_id)
        );

        CREATE TABLE IF NOT EXISTS strategies (
            strategy_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            is_enabled INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS strategy_versions (
            strategy_version_id TEXT PRIMARY KEY,
            strategy_id TEXT NOT NULL,
            version TEXT NOT NULL,
            config_json TEXT NOT NULL,
            is_active INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (strategy_id) REFERENCES strategies(strategy_id)
        );

        CREATE TABLE IF NOT EXISTS market_data_snapshots (
            snapshot_id TEXT PRIMARY KEY,
            venue TEXT NOT NULL,
            instrument TEXT NOT NULL,
            price REAL NOT NULL,
            timestamp INTEGER NOT NULL,
            metadata_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS signals (
            signal_id TEXT PRIMARY KEY,
            venue TEXT NOT NULL,
            instrument TEXT NOT NULL,
            timestamp INTEGER NOT NULL,
            direction TEXT NOT NULL,
            confidence REAL NOT NULL,
            entry_reference REAL NOT NULL,
            invalidation_level REAL NOT NULL,
            take_profit_targets_json TEXT NOT NULL,
            strategy_id TEXT NOT NULL,
            strategy_version TEXT NOT NULL,
            subscription_tier_visibility TEXT NOT NULL,
            status TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            FOREIGN KEY (strategy_id) REFERENCES strategies(strategy_id)
        );

        CREATE TABLE IF NOT EXISTS signal_deliveries (
            delivery_id TEXT PRIMARY KEY,
            signal_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            delivered_at INTEGER NOT NULL,
            delivery_latency_ms INTEGER NOT NULL,
            FOREIGN KEY (signal_id) REFERENCES signals(signal_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );

        CREATE TABLE IF NOT EXISTS venues (
            venue_id TEXT PRIMARY KEY,
            venue_key TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            enabled INTEGER NOT NULL,
            capabilities_json TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS execution_intents (
            intent_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            signal_id TEXT NOT NULL,
            venue_key TEXT NOT NULL,
            instrument TEXT NOT NULL,
            side TEXT NOT NULL,
            notional_wei TEXT NOT NULL,
            leverage_x INTEGER NOT NULL,
            status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(user_id),
            FOREIGN KEY (signal_id) REFERENCES signals(signal_id)
        );

        CREATE TABLE IF NOT EXISTS execution_attempts (
            attempt_id TEXT PRIMARY KEY,
            intent_id TEXT NOT NULL,
            attempt_no INTEGER NOT NULL,
            status TEXT NOT NULL,
            adapter TEXT NOT NULL,
            request_payload_json TEXT NOT NULL,
            response_payload_json TEXT NOT NULL,
            error_code TEXT NOT NULL,
            error_message TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (intent_id) REFERENCES execution_intents(intent_id)
        );

        CREATE TABLE IF NOT EXISTS position_snapshots (
            snapshot_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            venue_key TEXT NOT NULL,
            instrument TEXT NOT NULL,
            size REAL NOT NULL,
            entry_price REAL NOT NULL,
            unrealized_pnl REAL NOT NULL,
            timestamp INTEGER NOT NULL,
            metadata_json TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );

        CREATE TABLE IF NOT EXISTS risk_policies (
            policy_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            scope TEXT NOT NULL,
            enabled INTEGER NOT NULL,
            policy_json TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_events (
            event_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            actor_user_id TEXT NOT NULL,
            trace_id TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS feature_flags (
            flag_id TEXT PRIMARY KEY,
            key TEXT NOT NULL UNIQUE,
            enabled INTEGER NOT NULL,
            scope TEXT NOT NULL,
            description TEXT NOT NULL,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS admin_users (
            admin_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL UNIQUE,
            role TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );

        CREATE INDEX IF NOT EXISTS idx_wallets_address ON wallets(address);
        CREATE INDEX IF NOT EXISTS idx_entitlements_user ON subscription_entitlements(user_id, status, ends_at);
        CREATE INDEX IF NOT EXISTS idx_signals_time ON signals(timestamp DESC);
        CREATE INDEX IF NOT EXISTS idx_signals_strategy ON signals(strategy_id, strategy_version);
        CREATE INDEX IF NOT EXISTS idx_signal_delivery_user ON signal_deliveries(user_id, delivered_at DESC);
        CREATE INDEX IF NOT EXISTS idx_intents_user ON execution_intents(user_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_attempts_intent ON execution_attempts(intent_id, attempt_no DESC);
        CREATE INDEX IF NOT EXISTS idx_audit_trace ON audit_events(trace_id, created_at);
        """,
    ),
    (
        "0002_execution_job_queue",
        """
        CREATE TABLE IF NOT EXISTS execution_jobs (
            job_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            intent_id TEXT NOT NULL,
            approved INTEGER NOT NULL,
            status TEXT NOT NULL,
            attempts INTEGER NOT NULL,
            max_attempts INTEGER NOT NULL,
            next_run_at INTEGER NOT NULL,
            last_error TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS execution_dead_letters (
            dead_id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            intent_id TEXT NOT NULL,
            error_message TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (job_id) REFERENCES execution_jobs(job_id)
        );

        CREATE INDEX IF NOT EXISTS idx_execution_jobs_due
            ON execution_jobs(status, next_run_at, updated_at);
        CREATE INDEX IF NOT EXISTS idx_execution_dead_letters_job
            ON execution_dead_letters(job_id, created_at);
        """,
    ),
    (
        "0003_auto_execution_policies",
        """
        CREATE TABLE IF NOT EXISTS auto_execution_policies (
            policy_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            enabled INTEGER NOT NULL,
            min_confidence REAL NOT NULL,
            allowed_tiers_json TEXT NOT NULL,
            venue_key TEXT NOT NULL,
            max_notional_wei TEXT NOT NULL,
            leverage_x INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_auto_execution_policies_enabled
            ON auto_execution_policies(enabled, updated_at);
        CREATE INDEX IF NOT EXISTS idx_auto_execution_policies_user
            ON auto_execution_policies(user_id, enabled);
        """,
    ),
    (
        "0004_risk_presets",
        """
        CREATE TABLE IF NOT EXISTS risk_presets (
            preset_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            tier TEXT NOT NULL,
            policy_json TEXT NOT NULL,
            enabled INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS user_risk_assignments (
            assignment_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            preset_id TEXT NOT NULL,
            assigned_by TEXT NOT NULL,
            active INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            FOREIGN KEY (preset_id) REFERENCES risk_presets(preset_id)
        );

        CREATE INDEX IF NOT EXISTS idx_risk_presets_enabled
            ON risk_presets(enabled, tier, updated_at);
        CREATE INDEX IF NOT EXISTS idx_user_risk_assignments_user
            ON user_risk_assignments(user_id, active, updated_at);
        """,
    ),
    (
        "0005_idempotency_keys",
        """
        CREATE TABLE IF NOT EXISTS idempotency_keys (
            operation TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            idempotency_key TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            response_json TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (operation, owner_id, idempotency_key)
        );

        CREATE INDEX IF NOT EXISTS idx_idempotency_updated
            ON idempotency_keys(updated_at, operation);
        """,
    ),
    (
        "0006_rate_limit_counters",
        """
        CREATE TABLE IF NOT EXISTS rate_limit_counters (
            scope TEXT NOT NULL,
            actor_id TEXT NOT NULL,
            window_start INTEGER NOT NULL,
            count INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (scope, actor_id, window_start)
        );

        CREATE INDEX IF NOT EXISTS idx_rate_limit_counters_updated
            ON rate_limit_counters(updated_at, scope);
        """,
    ),
)


class Database:
    def __init__(self, path=":memory:"):
        self.path = path
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = RLock()

    def run_migrations(self):
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at INTEGER NOT NULL)"
            )
            applied = {
                row["version"]
                for row in self._conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for version, sql in MIGRATIONS:
                if version in applied:
                    continue
                self._conn.executescript(sql)
                self._conn.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (?, CAST(strftime('%s','now') AS INTEGER))",
                    (version,),
                )
            self._conn.commit()

    def execute(self, sql: str, params: Sequence = ()):  # noqa: B006
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def executemany(self, sql: str, rows: Iterable[Sequence]):
        with self._lock:
            cur = self._conn.executemany(sql, rows)
            self._conn.commit()
            return cur

    def query_one(self, sql: str, params: Sequence = ()):  # noqa: B006
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    def query_all(self, sql: str, params: Sequence = ()):  # noqa: B006
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self):
        with self._lock:
            self._conn.close()
