"""
划线与批注 —— 共读的灵魂。

批注是"楼"不是"条"：同一处划线，你说一句我回一句，叠成一个楼层。

锚点 = 段落序号 + 引文前60字。正文改过导致引文找不到了，静默跳过。
"""

import json
import os
import uuid
from pathlib import Path
from datetime import datetime, timezone

ANNOS_FILE = Path(
    os.environ.get("NOOK_ANNOS_FILE", "~/.nook/annotations.json")
).expanduser()


def _load() -> list[dict]:
    ANNOS_FILE.parent.mkdir(parents=True, exist_ok=True)
    if ANNOS_FILE.exists():
        return json.loads(ANNOS_FILE.read_text(encoding="utf-8"))
    return []


def _save(annos: list[dict]):
    ANNOS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ANNOS_FILE.write_text(
        json.dumps(annos, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def highlight(
    who: str, book_id: str, chapter: str, para: int, quote: str, note: str = ""
) -> dict:
    """
    划线并（可选）留一句批注。

    返回新建的批注对象。
    """
    annos = _load()
    anno_id = uuid.uuid4().hex[:8]
    floors = []
    if note:
        floors.append({
            "who": who,
            "text": note,
            "at": datetime.now(timezone.utc).isoformat(),
        })
    anno = {
        "id": anno_id,
        "book_id": book_id,
        "chapter": chapter,
        "anchor": {
            "para": para,
            "quote": quote[:60],
        },
        "floors": floors,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "created_by": who,
    }
    annos.append(anno)
    _save(annos)
    return anno


def reply(anno_id: str, who: str, text: str) -> str:
    """在某条划线下面回一层楼。"""
    annos = _load()
    for anno in annos:
        if anno["id"] == anno_id:
            anno["floors"].append({
                "who": who,
                "text": text,
                "at": datetime.now(timezone.utc).isoformat(),
            })
            _save(annos)
            return f"{who} 在 {anno_id} 下面回了一层"
    return f"找不到批注：{anno_id}"


def get_chapter_annotations(book_id: str, chapter: str) -> list[dict]:
    """获取某章的所有批注，按段落序号排序。"""
    annos = _load()
    chapter_annos = [
        a for a in annos
        if a["book_id"] == book_id and a["chapter"] == chapter
    ]
    chapter_annos.sort(key=lambda a: a["anchor"]["para"])
    return chapter_annos


def get_unread_annotations(book_id: str, reader: str) -> list[dict]:
    """
    获取某本书里对方的新批注（reader 还没回复过的楼）。

    逻辑：如果一条批注的最后一层不是 reader 写的，
    且批注里有别人的发言，就算"未读"。
    """
    annos = _load()
    unread = []
    for a in annos:
        if a["book_id"] != book_id:
            continue
        if not a["floors"]:
            continue
        last_floor = a["floors"][-1]
        has_other = any(f["who"] != reader for f in a["floors"])
        if has_other and last_floor["who"] != reader:
            unread.append(a)
    return unread


def get_all_annotations(book_id: str) -> list[dict]:
    """获取某本书的全部批注。"""
    annos = _load()
    return [a for a in annos if a["book_id"] == book_id]
