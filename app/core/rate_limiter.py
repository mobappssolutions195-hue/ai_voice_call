import time
from typing import Dict, List, Optional
from fastapi import HTTPException, status


class LoginRateLimiter:
    """
    In-memory rate limiter and temporary lockout tracker for login attempts.
    - Tracks failed attempts per identifier (email/username and/or client IP).
    - Locks out after max_attempts failures within window_seconds.
    - Locked out accounts receive HTTP 429 Too Many Requests.
    - Successful login clears failed attempts.
    """
    def __init__(self, max_attempts: int = 5, window_seconds: int = 300, lockout_seconds: int = 300):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self.failures: Dict[str, List[float]] = {}
        self.lockouts: Dict[str, float] = {}

    def check_lockout(self, key: str) -> None:
        if not key:
            return
        now = time.time()
        locked_until = self.lockouts.get(key)
        if locked_until:
            if now < locked_until:
                remaining = int(locked_until - now)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many failed login attempts. Account temporarily locked. Please try again later ({remaining}s remaining)."
                )
            else:
                del self.lockouts[key]
                self.failures.pop(key, None)

    def record_failure(self, key: str) -> None:
        if not key:
            return
        now = time.time()
        timestamps = self.failures.get(key, [])
        # Prune older than sliding window
        timestamps = [t for t in timestamps if now - t < self.window_seconds]
        timestamps.append(now)
        self.failures[key] = timestamps

        if len(timestamps) >= self.max_attempts:
            self.lockouts[key] = now + self.lockout_seconds
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts. Account temporarily locked for {self.lockout_seconds} seconds."
            )

    def record_success(self, key: str) -> None:
        if not key:
            return
        self.failures.pop(key, None)
        self.lockouts.pop(key, None)

    def reset(self) -> None:
        self.failures.clear()
        self.lockouts.clear()


login_rate_limiter = LoginRateLimiter(max_attempts=5, window_seconds=300, lockout_seconds=300)
