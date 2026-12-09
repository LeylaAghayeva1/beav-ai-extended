"""Monitoring and alerting (proposal section 4).

Every rule from the proposal is implemented here:

| What we watch                | Trigger                                         |
|------------------------------|-------------------------------------------------|
| Duplicate registration       | Telegram ID already linked to another account   |
| Failed logins                | 5 failures for the same account (15 min)        |
| Invalid invitations          | 5 expired/revoked/invalid invitation uses (10 min) |
| Backend health               | 3 failed health checks in a row (scripts/healthcheck_monitor.py) |
| Form submission errors       | 5 failed submissions within 1 minute            |
| AI service failures          | >10% failures in 5 min, with at least 20 requests |
| Telegram bot failures        | 3 failed message deliveries in a row            |

Alerts are logged, saved to the database (admins see them on the Admin page)
and sent to the team's Telegram channel when a bot is configured.
"""
import logging
import threading
import time
from collections import defaultdict, deque
from .database import SessionLocal
log = logging.getLogger("beav.monitoring")
_lock = threading.Lock()
def record_event(level: str, kind: str, message: str, detail: dict | None = None, notify_team: bool = True) -> None:
    """Log + store + (optionally) send to the team's Telegram channel."""
    text = f"[{level}] {message}"
    if level == "INFO":
        log.info(text)
    else:
        log.warning(text)
    try:
        from .models import SecurityEvent

        with SessionLocal() as db:
            db.add(SecurityEvent(level=level, kind=kind, message=message, detail=detail or {}))
            db.commit()
    except Exception:
        log.exception("Could not store security event")
    if notify_team and level != "INFO":
        from .telegram import send_team_alert

        send_team_alert(text)


class _Window:
    """Counts events per key inside a sliding time window."""
    def __init__(self, seconds: int, threshold: int):
        self.seconds = seconds
        self.threshold = threshold
        self.events: dict[str, deque] = defaultdict(deque)
        self.last_alert: dict[str, float] = {}
    def hit(self, key: str) -> bool:
        """Add an event. Returns True when the threshold is reached (once per window)."""
        now = time.time()
        with _lock:
            q = self.events[key]
            q.append(now)
            while q and q[0] < now - self.seconds:
                q.popleft()
            if len(q) >= self.threshold and now - self.last_alert.get(key, 0) > self.seconds:
                self.last_alert[key] = now
                return True
        return False
    def count(self, key: str) -> int:
        now = time.time()
        with _lock:
            q = self.events[key]
            while q and q[0] < now - self.seconds:
                q.popleft()
            return len(q)
    def clear(self, key: str) -> None:
        with _lock:
            self.events.pop(key, None)
    def reset(self) -> None:
        with _lock:
            self.events.clear()
            self.last_alert.clear()


failed_logins = _Window(seconds=15 * 60, threshold=5)
invalid_invites = _Window(seconds=10 * 60, threshold=5)
submission_errors = _Window(seconds=60, threshold=5)
_ai_calls: deque = deque() 
_ai_last_alert = 0.0

def duplicate_registration(telegram_id: str) -> None:
    record_event(
        "WARNING", "duplicate_registration",
        "Duplicate registration attempt detected: Telegram account already registered.",
        {"telegram_id_suffix": str(telegram_id)[-4:]},
    )
def failed_login(username: str, user_id: int | None) -> bool:
    """Returns True when the account just hit 5 failures (caller notifies the user)."""
    if failed_logins.hit(username.lower()):
        record_event("ALERT", "failed_logins", "Multiple failed login attempts detected for an account.",
                     {"username": username})
        return True
    return False
def login_locked(username: str) -> bool:
    return failed_logins.count(username.lower()) >= failed_logins.threshold
def invalid_invitation(reason: str) -> None:
    if invalid_invites.hit("global"):
        record_event("WARNING", "invalid_invitations", "Multiple invalid organization invitation attempts detected.",
                     {"last_reason": reason})
def submission_failed(reason: str) -> None:
    if submission_errors.hit("global"):
        record_event("WARNING", "submission_errors", "Form submission errors detected: 5 failures in the last minute.",
                     {"last_reason": reason})
def ai_request(ok: bool) -> None:
    global _ai_last_alert
    now = time.time()
    with _lock:
        _ai_calls.append((now, ok))
        while _ai_calls and _ai_calls[0][0] < now - 300:
            _ai_calls.popleft()
        total = len(_ai_calls)
        failed = sum(1 for _, good in _ai_calls if not good)
        trigger = total >= 20 and failed / total > 0.10 and now - _ai_last_alert > 300
        if trigger:
            _ai_last_alert = now
    if trigger:
        record_event("WARNING", "ai_failures", "AI service failure rate exceeded 10% in the last 5 minutes.",
                     {"requests": total, "failed": failed})
# AI form drafts cost money when Claude is on, so each person may make a limited number per hour.
DRAFT_LIMIT = 20
DRAFT_WINDOW_SECONDS = 3600
_draft_calls: dict[int, deque] = defaultdict(deque)


def allow_ai_draft(user_id: int) -> bool:
    """True if this user may make another AI form draft now (and counts it)."""
    now = time.time()
    with _lock:
        calls = _draft_calls[user_id]
        while calls and calls[0] < now - DRAFT_WINDOW_SECONDS:
            calls.popleft()
        if len(calls) >= DRAFT_LIMIT:
            return False
        calls.append(now)
        return True


def reset_all() -> None:
    """Used by tests."""
    global _ai_last_alert
    for w in (failed_logins, invalid_invites, submission_errors):
        w.reset()
    with _lock:
        _ai_calls.clear()
        _draft_calls.clear()
    _ai_last_alert = 0.0
