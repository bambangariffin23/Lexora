from collections import defaultdict, deque
import hashlib
import secrets
from threading import Lock
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plain-text password using Argon2."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plain-text password against an Argon2 hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def generate_token() -> str:
    """Generate a cryptographically random URL-safe token."""
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    """Hash a raw session token with SHA-256 before storing or querying in DB."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_csrf_token(expected: str, provided: str | None) -> bool:
    """Constant-time verification of CSRF token."""
    if not provided:
        return False
    return secrets.compare_digest(expected, provided)


class SlidingWindowRateLimiter:
    """Simple thread-safe in-memory sliding window rate limiter for auth endpoints."""

    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_attempts:
                return False
            bucket.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
