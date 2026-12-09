"""Telegram bot: account verification (FR-09), invitations (FR-15),
notifications (FR-13) and team alerts (monitoring).

If TELEGRAM_BOT_TOKEN is empty, nothing is sent and the website's
"simulate verification" button (DEV_MODE) is used instead.
"""
import logging
import threading
import time
import httpx
from .config import settings
log = logging.getLogger("beav.telegram")
_fail_lock = threading.Lock()
_consecutive_failures = 0
_stop = threading.Event()
def enabled() -> bool:
    return bool(settings.telegram_bot_token)
def _api(method: str) -> str:
    return f"https://api.telegram.org/bot{settings.telegram_bot_token}/{method}"
def _track(ok: bool) -> None:
    global _consecutive_failures
    with _fail_lock:
        _consecutive_failures = 0 if ok else _consecutive_failures + 1
        hit = _consecutive_failures == 3
    if hit:
        from .monitoring import record_event
        record_event("ALERT", "telegram_failures",
                     "Telegram bot service failure: 3 consecutive message delivery attempts failed.",
                     notify_team=False)

def send_message(chat_id: str | int, text: str, reply_markup: dict | None = None) -> bool:
    if not enabled() or not chat_id:
        log.info("Telegram disabled, message to %s skipped: %s", chat_id, text[:80])
        return False
    payload: dict = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        r = httpx.post(_api("sendMessage"), json=payload, timeout=10)
        ok = r.status_code == 200 and r.json().get("ok", False)
    except Exception as exc:
        log.warning("Telegram send failed: %s", exc)
        ok = False
    _track(ok)
    return ok

def send_async(chat_id: str | int, text: str) -> None:
    """Send without making the API request wait."""
    if enabled() and chat_id:
        threading.Thread(target=send_message, args=(chat_id, text), daemon=True).start()

def send_team_alert(text: str) -> None:
    if settings.telegram_alert_chat_id:
        send_async(settings.telegram_alert_chat_id, text)

def bot_link(payload: str) -> str:
    return f"https://t.me/{settings.telegram_bot_username}?start={payload}"

def _handle_update(update: dict) -> None:
    from .database import SessionLocal
    from .errors import ApiError
    from . import services
    with SessionLocal() as db:
        msg = update.get("message")
        if msg and msg.get("text", "").startswith("/start"):
            chat_id = msg["chat"]["id"]
            sender = msg.get("from", {})
            parts = msg["text"].split(maxsplit=1)
            arg = parts[1].strip() if len(parts) > 1 else ""
            if arg.startswith("inv_"):
                try:
                    inv = services.get_valid_invitation(db, arg[4:])
                    send_message(chat_id,
                                 f"You are invited to join \"{inv.organization.name}\" as {inv.role}.",
                                 {"inline_keyboard": [[
                                     {"text": "Accept", "callback_data": f"ia:{arg[4:]}"},
                                     {"text": "Decline", "callback_data": f"id:{arg[4:]}"},
                                 ]]})
                except ApiError as e:
                    send_message(chat_id, e.message)
            elif arg:
                try:
                    user = services.link_telegram(db, arg, str(sender.get("id")), sender.get("username"))
                    send_message(chat_id, f"Done! Your beav account @{user.username} is verified. "
                                          f"Go back to {settings.frontend_url}")
                except ApiError as e:
                    send_message(chat_id, e.message)
            else:
                send_message(chat_id, "Hi, I'm the beav bot. Open beav, go to 'Verify Telegram' "
                                      "and press the button there to link your account.")
            return

        cb = update.get("callback_query")
        if cb:
            data = cb.get("data", "")
            chat_id = cb["message"]["chat"]["id"]
            tg_id = str(cb["from"]["id"])
            try:
                httpx.post(_api("answerCallbackQuery"), json={"callback_query_id": cb["id"]}, timeout=10)
            except Exception:
                pass
            action, _, token = data.partition(":")
            user = services.user_by_telegram(db, tg_id)
            try:
                if action == "ia":
                    if not user:
                        send_message(chat_id, f"Please register at {settings.frontend_url}/invite/{token} "
                                              "and verify this Telegram account first.")
                        return
                    org = services.accept_invitation(db, token, user)
                    send_message(chat_id, f"Welcome to {org.name}! Open {settings.frontend_url}/org/{org.id}")
                elif action == "id":
                    services.decline_invitation(db, token, user)
                    send_message(chat_id, "Invitation declined.")
            except ApiError as e:
                send_message(chat_id, e.message)


def _poll_loop() -> None:
    offset = 0
    log.info("Telegram bot polling started (@%s)", settings.telegram_bot_username)
    while not _stop.is_set():
        try:
            r = httpx.get(_api("getUpdates"), params={"timeout": 25, "offset": offset}, timeout=35)
            for update in r.json().get("result", []):
                offset = update["update_id"] + 1
                try:
                    _handle_update(update)
                except Exception:
                    log.exception("Failed to handle Telegram update")
        except Exception as exc:
            log.warning("Telegram polling error: %s", exc)
            time.sleep(5)


def start_bot() -> None:
    if enabled():
        threading.Thread(target=_poll_loop, daemon=True, name="telegram-bot").start()


def stop_bot() -> None:
    _stop.set()
