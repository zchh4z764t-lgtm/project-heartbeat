"""
阅读进度同步。

两个人各自的进度独立记录。
打开书的时候能看到：你读到第几章第几段，ta 读到第几章第几段。
"""

import json
import os
from pathlib import Path
from datetime import datetime, timezone

PROGRESS_FILE = Path(
    os.environ.get("NOOK_PROGRESS_FILE", "~/.nook/progress.json")
).expanduser()


def _load() -> dict:
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    if PROGRESS_FILE.exists():
        return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    return {}


def _save(data: dict):
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def update_progress(who: str, book_id: str, chapter: str, para: int) -> str:
    """更新某人在某本书的阅读位置。"""
    data = _load()
    key = f"{who}:{book_id}"
    data[key] = {
        "chapter": chapter,
        "para": para,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    _save(data)
    return f"{who} 在《{book_id}》读到 {chapter} 第 {para} 段"


def get_progress(who: str, book_id: str) -> dict | None:
    """查询某人在某本书的阅读位置。"""
    data = _load()
    return data.get(f"{who}:{book_id}")


def get_both_progress(book_id: str) -> dict:
    """查询两个人在同一本书的阅读位置。"""
    data = _load()
    return {
        "小玥": data.get(f"小玥:{book_id}"),
        "克言": data.get(f"克言:{book_id}"),
    }
