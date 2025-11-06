import json
import os
from datetime import datetime
from typing import Dict, Any


def ensure_dir(path: str) -> None:
    """Create directory if not exists."""
    os.makedirs(path, exist_ok=True)


def log_conversation(data_root: str, record: Dict[str, Any]) -> str:
    """Append a conversation record to daily JSON log.

    Args:
        data_root: Base data directory (e.g., ./data/)
        record: Dict containing user_id, timestamp, user_text, ai_reply

    Returns:
        The file path where the record was saved.
    """
    logs_dir = os.path.join(data_root, "logs")
    ensure_dir(logs_dir)

    day = datetime.now().strftime("%Y%m%d")
    log_path = os.path.join(logs_dir, f"conversation_{day}.json")

    # If file not exists, create an empty list file
    if not os.path.exists(log_path):
        with open(log_path, "w", encoding="utf-8") as f:
            json.dump([], f, ensure_ascii=False)

    # Append new record
    with open(log_path, "r+", encoding="utf-8") as f:
        try:
            content = json.load(f)
            if not isinstance(content, list):
                content = []
        except Exception:
            content = []
        content.append(record)
        f.seek(0)
        json.dump(content, f, ensure_ascii=False, indent=2)
        f.truncate()

    return log_path


