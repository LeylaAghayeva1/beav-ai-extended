"""Backend health monitor (proposal section 4: "health check fails 3 consecutive times").
Runs outside the API (if the API is down, it can't alert about itself).
    cd backend && .venv/bin/python scripts/healthcheck_monitor.py
    # options: --url http://127.0.0.1:8000/api/v1/health --every 30
"""
import argparse
import logging
import os
import sys
import time
from pathlib import Path
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.config import settings  
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
ALERT = "[ALERT] Backend service may be down. Health check failed 3 times consecutively."


def send_alert(text: str) -> None:
    logging.error(text)
    if settings.telegram_bot_token and settings.telegram_alert_chat_id:
        try:
            httpx.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
                       json={"chat_id": settings.telegram_alert_chat_id, "text": text}, timeout=10)
        except Exception as exc:
            logging.error("Could not send Telegram alert: %s", exc)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=os.getenv("HEALTH_URL", "http://127.0.0.1:8000/api/v1/health"))
    parser.add_argument("--every", type=int, default=30, help="seconds between checks")
    args = parser.parse_args()

    failures, alerted = 0, False
    while True:
        try:
            ok = httpx.get(args.url, timeout=5).status_code == 200
        except Exception:
            ok = False
        if ok:
            if alerted:
                send_alert("[INFO] Backend is healthy again.")
            failures, alerted = 0, False
            logging.info("healthy")
        else:
            failures += 1
            logging.warning("health check failed (%d in a row)", failures)
            if failures >= 3 and not alerted:
                send_alert(ALERT)
                alerted = True
        time.sleep(args.every)


if __name__ == "__main__":
    main()