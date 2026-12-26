"""Keeps one visitor from taking the server away from everyone else.

The counts live in memory, so they start again after a restart and hold for one server process, which is how the app
runs. The address of a visitor is only as good as the proxy settings, see documentation/DEPLOYMENT.md.
"""

import ipaddress
import logging
import math
import shutil
import threading
import time
from collections import Counter, deque
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import Depends, HTTPException, Request

from app.config import get_settings
from app.models import User
from app.services.auth import current_user

log = logging.getLogger("uvicorn.error")

MINUTE, HOUR, DAY = 60, 3600, 86400
MAX_GUEST_PROJECTS, MAX_PROJECTS, MAX_MATERIALS = 20, 50, 100
MIN_FREE_DISK = 500 * 1024 * 1024
# AI models run one after another, so a longer queue only means longer waiting for everybody
MAX_AI_REQUESTS, MAX_AI_REQUESTS_EACH = 8, 3
# Pictures and reports have a queue of their own, so they do not wait behind the AI models
MAX_RENDERS, MAX_RENDERS_EACH = 6, 3


class Limiter:
    """Counts what happened under a key during the last seconds."""

    def __init__(self):
        self._lock = threading.Lock()
        self._hits: dict[str, tuple[int, deque[float]]] = {}
        self._swept = 0.0

    def hit(self, key: str, limit: int, seconds: int) -> int:
        """Count one more. Returns 0, or the seconds to wait when the limit is reached."""
        now = time.monotonic()
        with self._lock:
            if now - self._swept > MINUTE:
                self._swept = now
                self._hits = {k: (s, q) for k, (s, q) in self._hits.items() if q and q[-1] > now - s}
            _, times = self._hits.setdefault(key, (seconds, deque()))
            while times and times[0] <= now - seconds:
                times.popleft()
            if len(times) >= limit:
                return max(math.ceil(times[0] + seconds - now), 1) if times else seconds
            times.append(now)
            return 0

    def forget(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = Limiter()


def address(request: Request) -> str:
    """Who is asking. One IPv6 customer owns a whole /64 network, so that counts as one visitor."""
    host = request.client.host if request.client else "unknown"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    if ip.version == 4:
        return host
    return str(ip.ipv4_mapped or ipaddress.ip_network((int(ip) >> 64 << 64, 64)))


def check(key: str, limit: int, seconds: int) -> None:
    if wait := limiter.hit(key, limit, seconds):
        log.warning("Limit reached: %s", key.split(":")[0] if "@" in key else key)
        when = f"{wait} seconds" if wait < 90 else f"{math.ceil(wait / 60)} minutes"
        raise HTTPException(429, f"That was too many requests. Try again in {when}.", {"Retry-After": str(wait)})


async def every_request(request: Request) -> None:
    check(f"all:{address(request)}", 1200, MINUTE)


def throttle(name: str, limit: int, seconds: int):
    """A limit for one user. New guests are free, so an address gets a limit too: four times as much."""

    def dependency(request: Request, user: User = Depends(current_user)) -> None:
        check(f"{name}:user:{user.id}", limit, seconds)
        check(f"{name}:address:{address(request)}", 4 * limit, seconds)

    return Depends(dependency)


def check_paid(request: Request, user: User, limit: int) -> None:
    """Services the owner pays for. Counted per day, on top of the limits per minute."""
    check(f"paid:user:{user.id}", limit, DAY)
    check(f"paid:address:{address(request)}", 2 * limit, DAY)


# --- Sign-in ---------------------------------------------------------------------------------------------------


def _login_keys(request: Request, email: str) -> tuple[str, str]:
    return f"login:pair:{address(request)}:{email}", f"login:account:{email}"


def check_login(request: Request, email: str) -> None:
    """Called before the password is looked at, and the same for unknown emails, so it reveals nothing.

    One address runs out of tries before the limit of the whole account is reached. It cannot lock the owner out alone.
    """
    pair, account = _login_keys(request, email)
    check(pair, 10, 15 * MINUTE)
    check(f"login:address:{address(request)}", 30, 15 * MINUTE)
    check(account, 50, HOUR)


def login_worked(request: Request, email: str) -> None:
    limiter.forget(*_login_keys(request, email))


# --- Heavy work ------------------------------------------------------------------------------------------------

_working: Counter[str] = Counter()
_rendering: Counter[str] = Counter()
_working_lock = threading.Lock()
# Of the pictures and reports in the queue, this many are made at the same time
drawing = threading.BoundedSemaphore(2)


@contextmanager
def _place(queue: Counter[str], user: User, most: int, each: int) -> Iterator[None]:
    """A place in a short queue. A full queue answers at once instead of piling up."""
    key = user.id  # read now: after a failed commit the user can no longer be read
    with _working_lock:
        if queue.total() >= most or queue[key] >= each:
            raise HTTPException(503, "The server is busy right now. Try again in a minute.", {"Retry-After": "30"})
        queue[key] += 1
    try:
        yield
    finally:
        with _working_lock:
            queue[key] -= 1
            if not queue[key]:
                del queue[key]


def _ai_turn(user: User = Depends(current_user)) -> Iterator[None]:
    with _place(_working, user, MAX_AI_REQUESTS, MAX_AI_REQUESTS_EACH):
        yield


def _render_turn(user: User = Depends(current_user)) -> Iterator[None]:
    with _place(_rendering, user, MAX_RENDERS, MAX_RENDERS_EACH):
        yield


# "function" gives the place back when the work is done, not when a slow visitor has downloaded the answer
ai_turn = Depends(_ai_turn, scope="function")
render_turn = Depends(_render_turn, scope="function")


def _disk_space() -> None:
    if shutil.disk_usage(get_settings().storage_dir).free < MIN_FREE_DISK:
        raise HTTPException(507, "This server has no room for more photos right now.")


disk_space = Depends(_disk_space)
