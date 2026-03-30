import hashlib
import secrets
import time
import uuid

from .audit import AuditLog
from .config import AppConfig
from .db import Database
from .errors import DomainError


class AuthService:
    def __init__(self, db: Database, config: AppConfig, audit: AuditLog):
        self.db = db
        self.config = config
        self.audit = audit

    @staticmethod
    def normalize_wallet(address: str) -> str:
        wallet = str(address or "").strip().lower()
        if not wallet.startswith("0x"):
            raise DomainError("invalid_wallet", "wallet address must start with 0x")
        if len(wallet) != 42:
            raise DomainError("invalid_wallet", "wallet address must have 42 characters")
        int(wallet[2:], 16)
        return wallet

    def issue_wallet_challenge(self, wallet_address: str, trace_id: str = ""):
        wallet = self.normalize_wallet(wallet_address)
        now_ts = int(time.time())
        challenge_id = uuid.uuid4().hex
        challenge_nonce = secrets.token_hex(16)
        challenge = f"OmegaClaw login challenge:{challenge_nonce}"
        self.db.execute(
            """
            INSERT INTO wallet_challenges(challenge_id,wallet_address,challenge,created_at,expires_at,consumed_at)
            VALUES(?,?,?,?,?,NULL)
            """,
            (
                challenge_id,
                wallet,
                challenge,
                now_ts,
                now_ts + self.config.challenge_ttl_seconds,
            ),
        )
        self.audit.write(
            "wallet.challenge_issued",
            "system",
            trace_id,
            {"wallet_address": wallet, "challenge_id": challenge_id},
        )
        return {
            "challenge_id": challenge_id,
            "challenge": challenge,
            "expires_at": now_ts + self.config.challenge_ttl_seconds,
        }

    @staticmethod
    def expected_signature(wallet_address: str, challenge: str) -> str:
        # Placeholder for deterministic test signing. Replace with EIP-191 verification in production.
        payload = f"{wallet_address.lower()}|{challenge}".encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def verify_wallet_signature(
        self,
        wallet_address: str,
        challenge_id: str,
        signature: str,
        trace_id: str = "",
    ):
        wallet = self.normalize_wallet(wallet_address)
        challenge_row = self.db.query_one(
            "SELECT * FROM wallet_challenges WHERE challenge_id = ?",
            (challenge_id,),
        )
        if not challenge_row:
            raise DomainError("challenge_not_found", "challenge_id not found", 404)
        now_ts = int(time.time())
        if challenge_row["wallet_address"] != wallet:
            raise DomainError("challenge_wallet_mismatch", "challenge does not belong to wallet")
        if challenge_row["consumed_at"]:
            raise DomainError("challenge_already_used", "challenge was already consumed")
        if now_ts > challenge_row["expires_at"]:
            raise DomainError("challenge_expired", "challenge has expired")

        expected = self.expected_signature(wallet, challenge_row["challenge"])
        if str(signature or "").strip().lower() != expected.lower():
            raise DomainError("invalid_signature", "wallet signature verification failed", 401)

        self.db.execute(
            "UPDATE wallet_challenges SET consumed_at = ? WHERE challenge_id = ?",
            (now_ts, challenge_id),
        )

        user = self.db.query_one(
            "SELECT user_id FROM wallets WHERE address = ?",
            (wallet,),
        )
        if user:
            user_id = user["user_id"]
        else:
            user_id = uuid.uuid4().hex
            wallet_id = uuid.uuid4().hex
            self.db.execute(
                "INSERT INTO users(user_id,created_at,status) VALUES(?,?,?)",
                (user_id, now_ts, "active"),
            )
            self.db.execute(
                "INSERT INTO wallets(wallet_id,user_id,address,created_at,verified_at) VALUES(?,?,?,?,?)",
                (wallet_id, user_id, wallet, now_ts, now_ts),
            )

        session_id = uuid.uuid4().hex
        self.db.execute(
            "INSERT INTO sessions(session_id,user_id,wallet_address,issued_at,expires_at) VALUES(?,?,?,?,?)",
            (
                session_id,
                user_id,
                wallet,
                now_ts,
                now_ts + self.config.session_ttl_seconds,
            ),
        )
        self.audit.write(
            "wallet.verified",
            user_id,
            trace_id,
            {
                "wallet_address": wallet,
                "challenge_id": challenge_id,
                "session_id": session_id,
            },
        )
        return {
            "user_id": user_id,
            "session_id": session_id,
            "wallet_address": wallet,
            "expires_at": now_ts + self.config.session_ttl_seconds,
        }

    def user_from_session(self, session_id: str):
        now_ts = int(time.time())
        row = self.db.query_one(
            "SELECT user_id, wallet_address, expires_at FROM sessions WHERE session_id = ?",
            (session_id,),
        )
        if not row or now_ts > row["expires_at"]:
            raise DomainError("invalid_session", "session is invalid or expired", 401)
        return {
            "user_id": row["user_id"],
            "wallet_address": row["wallet_address"],
            "expires_at": row["expires_at"],
        }
