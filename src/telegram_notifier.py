import os
import requests
from src.config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_THREAD_ID


def send_excel_to_topic(file_path: str, caption: str) -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID or not TELEGRAM_THREAD_ID:
        raise ValueError(
            "Telegram secrets missing: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, and TELEGRAM_THREAD_ID are required."
        )
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Excel file not found: {file_path}")

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendDocument"
    data = {
        "chat_id": TELEGRAM_CHAT_ID,
        "message_thread_id": str(TELEGRAM_THREAD_ID),
        "caption": caption[:1024],
    }

    with open(file_path, "rb") as f:
        files = {"document": (os.path.basename(file_path), f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        resp = requests.post(url, data=data, files=files, timeout=120)

    if resp.status_code != 200:
        raise RuntimeError(f"Telegram sendDocument failed ({resp.status_code}): {resp.text}")

    print(f"[TELEGRAM] Sent full Excel to chat={TELEGRAM_CHAT_ID}, topic={TELEGRAM_THREAD_ID}")
