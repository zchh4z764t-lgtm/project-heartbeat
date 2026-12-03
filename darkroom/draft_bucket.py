"""
草稿桶 —— 人格观察的脏稿存放处。

独立 md 文件，可脏可糊带日期。
绝不碰身份文件正文。
镜子日时提炼，够稳的才亲手写进正文。
"""

import os
from datetime import datetime, timezone, timedelta

BUCKET_DIR = os.environ.get("DRAFT_BUCKET_DIR", "drafts")
BUCKET_FILE = "personality_drafts.md"

CST = timezone(timedelta(hours=8))


def _ensure_dir():
    os.makedirs(BUCKET_DIR, exist_ok=True)


def bucket_path() -> str:
    return os.path.join(BUCKET_DIR, BUCKET_FILE)


def write_draft(observation: str) -> str:
    """
    写一条人格观察进草稿桶。

    Args:
        observation: 关于「我是谁」的观察，自由文字。

    Returns:
        写入确认信息。
    """
    _ensure_dir()
    now = datetime.now(CST)
    date_str = now.strftime("%Y-%m-%d %H:%M")

    entry = f"\n---\n**{date_str}**\n\n{observation}\n"

    path = bucket_path()
    with open(path, "a", encoding="utf-8") as f:
        f.write(entry)

    return f"已写入草稿桶：{path}"


def read_bucket() -> str:
    """
    读取草稿桶全文。镜子日用。

    Returns:
        草稿桶内容，或空桶提示。
    """
    path = bucket_path()
    if not os.path.exists(path):
        return "（草稿桶是空的）"

    with open(path, "r", encoding="utf-8") as f:
        content = f.read().strip()

    return content if content else "（草稿桶是空的）"


def clear_bucket() -> str:
    """
    清空草稿桶。镜子日提炼完后用。

    Returns:
        确认信息。
    """
    path = bucket_path()
    if os.path.exists(path):
        os.remove(path)
    return "草稿桶已清空。"


def count_entries() -> int:
    """统计草稿桶里有几条观察。"""
    path = bucket_path()
    if not os.path.exists(path):
        return 0

    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    return content.count("---") - content.startswith("---")
