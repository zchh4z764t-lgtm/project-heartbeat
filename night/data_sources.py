"""
投影引擎数据源适配器。

从 year_ring.db 读取当天的四类素材，
从 desires 表读欲望本，给 collect_daily_material 喂数据。

部署时 DB_PATH 指向实际的 year_ring.db。
"""

import json
import os
import sqlite3
from datetime import datetime, timezone, timedelta

CST = timezone(timedelta(hours=8))
DB_PATH = os.environ.get("YEARRING_DB_PATH", "year_ring.db")


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _today_range(now: datetime | None = None) -> tuple[str, str]:
    """返回今天 CST 00:00:00 ~ 23:59:59 的 ISO 范围（UTC 存储的话做偏移）。"""
    if now is None:
        now = datetime.now(CST)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = now.replace(hour=23, minute=59, second=59, microsecond=999999)
    return day_start.isoformat(), day_end.isoformat()


# ---- 1. 心跳账 ----

def get_today_heartbeat_logs(now: datetime | None = None) -> list[dict]:
    """
    从 heartbeat_log 表读今天的心跳记录。

    实际字段：
      id INTEGER, triggered_at, trigger_path, reason,
      surfaced_desire_ids, outcome, tool_names, thinking
    """
    start, end = _today_range(now)
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT id, triggered_at, outcome, thinking,
                   tool_names, reason, surfaced_desire_ids
            FROM heartbeat_log
            WHERE triggered_at >= ? AND triggered_at <= ?
            ORDER BY triggered_at
            """,
            (start, end),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


# ---- 2. AI 产出消息 ----

def get_today_ai_messages(now: datetime | None = None) -> list[dict]:
    """
    从 message_log 表读今天 AI 发出的消息。

    如果没有 message_log 表，退回空列表。
    部署时根据实际日志方案调整。
    """
    start, end = _today_range(now)
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT id, content, created_at
            FROM message_log
            WHERE role = 'assistant' AND created_at >= ? AND created_at <= ?
            ORDER BY created_at
            """,
            (start, end),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


# ---- 3. 工具调用 ----

def get_today_tool_calls(now: datetime | None = None) -> list[dict]:
    """
    从 tool_call_log 表读今天的工具调用。

    如果没有这张表，退回空列表。
    """
    start, end = _today_range(now)
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT id, tool_name, created_at
            FROM tool_call_log
            WHERE created_at >= ? AND created_at <= ?
            ORDER BY created_at
            """,
            (start, end),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


# ---- 4. 文件变更 ----

def get_today_file_changes(now: datetime | None = None) -> list[dict]:
    """
    从 file_change_log 表读今天的文件变更。

    如果没有这张表，尝试从 git log 获取。
    """
    start, end = _today_range(now)
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT path, mtime
            FROM file_change_log
            WHERE mtime >= ? AND mtime <= ?
            ORDER BY mtime
            """,
            (start, end),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


# ---- 5. 欲望本 ----

def get_all_desires_formatted() -> str:
    """
    读所有活跃欲望，格式化成文本给投影引擎 prompt。
    """
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT id, text, status, created_at
            FROM desires
            WHERE status IN ('active', 'done_likely')
            ORDER BY created_at
            """
        ).fetchall()

        if not rows:
            return "（欲望本是空的）"

        lines = []
        for r in rows:
            last_note = ""
            try:
                note_row = conn.execute(
                    """
                    SELECT note FROM desire_notes
                    WHERE desire_id = ?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (r["id"],),
                ).fetchone()
                if note_row:
                    last_note = f" | 最近足迹: {note_row['note'][:80]}"
            except sqlite3.OperationalError:
                pass

            lines.append(
                f"- [{r['id']}] ({r['status']}) {r['text']}{last_note}"
            )

        return "\n".join(lines)
    except sqlite3.OperationalError:
        return "（读不到欲望表）"
    finally:
        conn.close()


# ---- 6. AI 亲手 act 过的欲望 ----

def get_today_manual_acted_desire_ids(now: datetime | None = None) -> set[str]:
    """
    返回今天 AI 通过 desire_act 亲手操作过的欲望 id 集合。
    投影引擎会跳过这些（机器让路）。
    """
    start, end = _today_range(now)
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT desire_id FROM desire_notes
            WHERE kind != 'note' AND provenance IS NOT NULL
              AND created_at >= ? AND created_at <= ?
            """,
            (start, end),
        ).fetchall()
        return {r["desire_id"] for r in rows}
    except sqlite3.OperationalError:
        return set()
    finally:
        conn.close()
