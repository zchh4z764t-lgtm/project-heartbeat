"""
共读书架 —— 管理书目、章节、正文。

每本书是一个文件夹，章节是里面的 markdown 文件。
文件夹名即 book_id，章节按文件名排序。
"""

import os
import json
from pathlib import Path
from datetime import datetime, timezone

# 默认书目录，可通过环境变量覆盖
BOOKS_DIR = Path(os.environ.get("NOOK_BOOKS_DIR", "~/.nook/books")).expanduser()


def _ensure_dirs():
    BOOKS_DIR.mkdir(parents=True, exist_ok=True)


def list_books() -> list[dict]:
    """列出书架上所有书。"""
    _ensure_dirs()
    books = []
    for entry in sorted(BOOKS_DIR.iterdir()):
        if entry.is_dir():
            meta_file = entry / "meta.json"
            meta = {}
            if meta_file.exists():
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            chapters = sorted(
                f.stem for f in entry.iterdir()
                if f.suffix == ".md" and f.name != "meta.json"
            )
            books.append({
                "id": entry.name,
                "title": meta.get("title", entry.name),
                "author": meta.get("author", ""),
                "chapters": chapters,
                "chapter_count": len(chapters),
            })
    return books


def add_book(book_id: str, title: str, author: str = "") -> str:
    """新建一本书的文件夹和元数据。"""
    _ensure_dirs()
    book_dir = BOOKS_DIR / book_id
    if book_dir.exists():
        return f"书已存在：{book_id}"
    book_dir.mkdir(parents=True)
    meta = {
        "title": title,
        "author": author,
        "added_at": datetime.now(timezone.utc).isoformat(),
    }
    (book_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return f"已添加：《{title}》"


def add_chapter(book_id: str, chapter_name: str, content: str) -> str:
    """给某本书添加一个章节（markdown 正文）。"""
    _ensure_dirs()
    book_dir = BOOKS_DIR / book_id
    if not book_dir.exists():
        return f"书不存在：{book_id}"
    chapter_file = book_dir / f"{chapter_name}.md"
    chapter_file.write_text(content, encoding="utf-8")
    return f"已添加章节：{chapter_name}"


def read_chapter(book_id: str, chapter_name: str) -> dict | None:
    """读取某章正文，按段落切分返回。"""
    _ensure_dirs()
    chapter_file = BOOKS_DIR / book_id / f"{chapter_name}.md"
    if not chapter_file.exists():
        return None
    text = chapter_file.read_text(encoding="utf-8")
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    return {
        "book_id": book_id,
        "chapter": chapter_name,
        "paragraphs": paragraphs,
        "paragraph_count": len(paragraphs),
    }


def list_chapters(book_id: str) -> list[str]:
    """列出某本书的所有章节名。"""
    _ensure_dirs()
    book_dir = BOOKS_DIR / book_id
    if not book_dir.exists():
        return []
    return sorted(
        f.stem for f in book_dir.iterdir()
        if f.suffix == ".md"
    )
