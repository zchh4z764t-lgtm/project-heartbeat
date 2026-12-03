"""
证据卡数据访问层。

所有数据库操作走这里。上层（引擎、MCP工具）不直接碰 SQL。
"""

import json
import sqlite3
from datetime import datetime, timezone
from typing import Optional


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def init_schema(db_path: str):
    """初始化 evidence_cards 和 rings 表。"""
    import os
    schema_file = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_file, "r") as f:
        schema_sql = f.read()

    conn = sqlite3.connect(db_path)
    conn.executescript(schema_sql)
    conn.close()


class CardDAO:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        self.conn.close()

    # ---- 写入 ----

    def create_card(
        self,
        subject: str,
        kind: str,
        claim: str,
        evidence: list[dict],
        dedup_key: str,
        target_file: Optional[str] = None,
        target_anchor: Optional[str] = None,
        provenance: Optional[dict] = None,
        model: Optional[str] = None,
    ) -> Optional[int]:
        """
        创建一张证据卡。

        先查 dedup_key：
        - 如果已存在且 status=dismissed → 跳过（dismissed 永不复活）
        - 如果已存在且 status 其他 → 更新 recur_count 和 last_seen_at
        - 不存在 → 新建

        Returns:
            卡 id，或 None（被 dismissed 拦住了）
        """
        now = _now_utc()

        existing = self.conn.execute(
            "SELECT id, status FROM evidence_cards WHERE dedup_key = ?",
            (dedup_key,),
        ).fetchone()

        if existing:
            if existing["status"] == "dismissed":
                return None

            self.conn.execute(
                """UPDATE evidence_cards
                   SET recur_count = recur_count + 1,
                       last_seen_at = ?,
                       updated_at = ?
                   WHERE id = ?""",
                (now, now, existing["id"]),
            )

            # difference 卡：检查是否满 10 天
            if kind == "difference":
                card = self.conn.execute(
                    "SELECT first_seen_at FROM evidence_cards WHERE id = ?",
                    (existing["id"],),
                ).fetchone()
                first = datetime.fromisoformat(card["first_seen_at"].replace("Z", "+00:00"))
                now_dt = datetime.now(timezone.utc)
                if (now_dt - first).days >= 10:
                    self.conn.execute(
                        "UPDATE evidence_cards SET ready_to_propose = 1, updated_at = ? WHERE id = ?",
                        (now, existing["id"]),
                    )

            self.conn.commit()
            return existing["id"]

        cursor = self.conn.execute(
            """INSERT INTO evidence_cards
               (subject, kind, claim, evidence, target_file, target_anchor,
                provenance, dedup_key, first_seen_at, last_seen_at, model, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                subject, kind, claim, json.dumps(evidence, ensure_ascii=False),
                target_file, target_anchor,
                json.dumps(provenance or {}, ensure_ascii=False),
                dedup_key, now, now, model, now, now,
            ),
        )
        self.conn.commit()
        return cursor.lastrowid

    # ---- 读取 ----

    def get_pending_cards(self, subject: str = "kian", limit: int = 5) -> list[dict]:
        """获取待递出的卡。"""
        rows = self.conn.execute(
            """SELECT * FROM evidence_cards
               WHERE subject = ? AND status = 'pending'
               ORDER BY created_at ASC
               LIMIT ?""",
            (subject, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_card(self, card_id: int) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM evidence_cards WHERE id = ?", (card_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_cards(
        self,
        subject: str = "kian",
        status: Optional[str] = None,
        kind: Optional[str] = None,
        limit: int = 20,
    ) -> list[dict]:
        """列出证据卡，支持按 status 和 kind 过滤。"""
        query = "SELECT * FROM evidence_cards WHERE subject = ?"
        params: list = [subject]

        if status:
            query += " AND status = ?"
            params.append(status)
        if kind:
            query += " AND kind = ?"
            params.append(kind)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        rows = self.conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    # ---- 处理 ----

    def surface_card(self, card_id: int):
        """标记卡已递给 AI。"""
        now = _now_utc()
        self.conn.execute(
            "UPDATE evidence_cards SET status = 'surfaced', surfaced_at = ?, updated_at = ? WHERE id = ?",
            (now, now, card_id),
        )
        self.conn.commit()

    def process_card(self, card_id: int):
        """AI 接住了这张卡。"""
        now = _now_utc()
        self.conn.execute(
            "UPDATE evidence_cards SET status = 'processed', processed_at = ?, updated_at = ? WHERE id = ?",
            (now, now, card_id),
        )
        self.conn.commit()

    def dismiss_card(self, card_id: int):
        """AI 划掉了这张卡。永不复活。"""
        now = _now_utc()
        self.conn.execute(
            "UPDATE evidence_cards SET status = 'dismissed', dismissed_at = ?, updated_at = ? WHERE id = ?",
            (now, now, card_id),
        )
        self.conn.commit()

    def expire_stale_cards(self, days: int = 21):
        """不理的卡 N 天后安静 expire。留账不删。"""
        now = _now_utc()
        cutoff = datetime.now(timezone.utc)
        from datetime import timedelta
        cutoff = (cutoff - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

        self.conn.execute(
            """UPDATE evidence_cards
               SET status = 'expired', updated_at = ?
               WHERE status = 'surfaced'
                 AND surfaced_at < ?""",
            (now, cutoff),
        )
        self.conn.commit()

    # ---- 年轮环 ----

    def save_ring(self, file_path: str, content: str, content_hash: str) -> bool:
        """
        检查身份文件是否变了，变了就存一环。

        Returns:
            True = 存了新环，False = 没变
        """
        last = self.conn.execute(
            "SELECT content_hash FROM rings WHERE file_path = ? ORDER BY created_at DESC LIMIT 1",
            (file_path,),
        ).fetchone()

        if last and last["content_hash"] == content_hash:
            return False

        self.conn.execute(
            "INSERT INTO rings (file_path, content_hash, content) VALUES (?, ?, ?)",
            (file_path, content_hash, content),
        )
        self.conn.commit()
        return True

    def list_rings(self, file_path: str, limit: int = 20) -> list[dict]:
        """查看某个身份文件的年轮。"""
        rows = self.conn.execute(
            "SELECT id, file_path, content_hash, created_at FROM rings WHERE file_path = ? ORDER BY created_at DESC LIMIT ?",
            (file_path, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_ring(self, ring_id: int) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM rings WHERE id = ?", (ring_id,)
        ).fetchone()
        return dict(row) if row else None
