"""Password hashing (Member 3).

Passwords are NEVER stored in plain text. We store:
    salt (16 random bytes) + PBKDF2-HMAC-SHA256(password, salt, 100 000 rounds)
A wrong password gives a different hash, so it is rejected.
hmac.compare_digest compares in constant time (no timing leak).
"""
import hashlib
import hmac
import os
import secrets

ROUNDS = 100_000  # about 50 ms: slow for attackers, fast enough for login


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS)
    return f"pbkdf2${ROUNDS}${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(),
                                 bytes.fromhex(salt_hex), int(rounds))
    return hmac.compare_digest(digest.hex(), digest_hex)


def new_token() -> str:
    """Random session token so a phone can log back in after a reload."""
    return secrets.token_urlsafe(24)
