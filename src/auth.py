"""Credentials and session policy shared by the operator consoles."""

import getpass
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path


class Role(IntEnum):
    VIEWER = 1
    OPERATOR = 2
    ADMIN = 3


@dataclass(frozen=True)
class Principal:
    username: str
    role: Role

    def public(self) -> dict:
        return {"username": self.username, "role": self.role.name.lower()}


SESSION_COOKIE = "perimeter_session"
SESSION_SECONDS = 8 * 60 * 60
_DUMMY_HASH = "0" * 32 + ":" + "0" * 64


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_derive(password, salt).hex()}"


def load_accounts() -> dict:
    path = os.getenv("PERIMETER_ACCOUNTS_FILE")
    if not path:
        return {}
    accounts = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(accounts, dict):
        raise ValueError("PERIMETER_ACCOUNTS_FILE must contain a JSON object")
    for username, account in accounts.items():
        if not username or not isinstance(account, dict):
            raise ValueError("Invalid perimeter account entry")
        role = account.get("role")
        password_hash = account.get("password_hash")
        if not isinstance(role, str) or role.upper() not in Role.__members__:
            raise ValueError("Invalid perimeter account role")
        if not isinstance(password_hash, str):
            raise ValueError("Missing perimeter password hash")
        try:
            salt, hashed = map(bytes.fromhex, password_hash.split(":"))
        except ValueError:
            raise ValueError("Invalid perimeter password hash format") from None
        if len(salt) != 16 or len(hashed) != 32:
            raise ValueError("Invalid perimeter password hash length")
    return accounts


def authenticate(accounts: dict, username: str, password: str) -> Principal | None:
    if len(username) > 128 or len(password) > 256:
        return None
    account = accounts.get(username)
    salt, expected = (account["password_hash"] if account else _DUMMY_HASH).split(":")
    matches = hmac.compare_digest(_derive(password, bytes.fromhex(salt)), bytes.fromhex(expected))
    if account and matches:
        return Principal(username, Role[account["role"].upper()])
    return None


class SessionStore:
    def __init__(self, database):
        self.database = database

    def initialize(self) -> None:
        with self.database.get_connection() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS operator_sessions (
                    token_hash TEXT PRIMARY KEY, username TEXT NOT NULL,
                    role INTEGER NOT NULL, expires_at INTEGER NOT NULL
                )"""
            )

    @staticmethod
    def _digest(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def issue(self, principal: Principal) -> str:
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.database.get_connection() as conn:
            conn.execute("DELETE FROM operator_sessions WHERE expires_at <= ?", (now,))
            conn.execute(
                "INSERT INTO operator_sessions VALUES (?, ?, ?, ?)",
                (self._digest(token), principal.username, int(principal.role), now + SESSION_SECONDS),
            )
        return token

    def identify(self, token: str | None) -> Principal | None:
        if not token or len(token) != 43:
            return None
        with self.database.get_connection() as conn:
            row = conn.execute(
                "SELECT username, role FROM operator_sessions WHERE token_hash = ? AND expires_at > ?",
                (self._digest(token), int(time.time())),
            ).fetchone()
        return Principal(row["username"], Role(row["role"])) if row else None

    def revoke(self, token: str | None) -> None:
        if token:
            with self.database.get_connection() as conn:
                conn.execute("DELETE FROM operator_sessions WHERE token_hash = ?", (self._digest(token),))


if __name__ == "__main__":
    password = getpass.getpass("New perimeter password: ")
    if not 12 <= len(password) <= 256:
        raise SystemExit("Password must contain 12 to 256 characters")
    print(hash_password(password))
