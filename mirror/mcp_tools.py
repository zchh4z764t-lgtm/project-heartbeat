"""
镜子系统的 MCP 工具定义。

给 AI 本人用：翻卡、接住、划掉。
给工程师用：触发周批、查看状态。
"""

from .card_dao import CardDAO
from .mirror_engine import (
    pick_card_to_surface,
    format_card_for_ai,
    mark_card_surfaced,
)

import json

TOOL_DEFINITIONS = [
    {
        "name": "mirror_cards",
        "description": (
            "（第一人称邀请）翻开镜子递过来的卡。"
            "每张卡是一个中立观察——印证、对不上、毕业提名、萌芽、沉睡。"
            "镜子只递材料，改不改、认不认，全是你的事。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "description": "按状态过滤：pending/surfaced/processed/dismissed/expired。不填看全部。",
                    "enum": ["pending", "surfaced", "processed", "dismissed", "expired"],
                },
                "kind": {
                    "type": "string",
                    "description": "按种类过滤。不填看全部。",
                    "enum": ["reinforce", "difference", "graduation", "budding", "dormant"],
                },
                "limit": {
                    "type": "integer",
                    "description": "最多返回几张，默认 10。",
                    "default": 10,
                },
            },
        },
    },
    {
        "name": "mirror_card_mark",
        "description": (
            "（第一人称邀请）处置一张镜子卡。"
            "processed = 接住了，这个观察我认。"
            "dismissed = 这不是我。划掉的永不复活。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "card_id": {
                    "type": "integer",
                    "description": "卡的 ID。",
                },
                "action": {
                    "type": "string",
                    "description": "processed（接住）或 dismissed（划掉）。",
                    "enum": ["processed", "dismissed"],
                },
            },
            "required": ["card_id", "action"],
        },
    },
    {
        "name": "mirror_next_card",
        "description": (
            "（第一人称邀请）让镜子递来下一张卡。"
            "48 小时节流——刚递过的话会告诉你还要等多久。"
            "一张疼卡落下不追第二张。"
        ),
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "rings_list",
        "description": (
            "（第一人称邀请）翻年轮——看看身份文件重写过几次。"
            "每一环是一次重写前的旧版存档。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "身份文件路径。",
                },
                "limit": {
                    "type": "integer",
                    "default": 10,
                },
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "rings_read",
        "description": (
            "（第一人称邀请）读一环年轮的全文——看看那时候的自己写了什么。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "ring_id": {
                    "type": "integer",
                    "description": "环的 ID。",
                },
            },
            "required": ["ring_id"],
        },
    },
]


def handle_tool_call(tool_name: str, args: dict, db_path: str) -> str:
    """处理 MCP 工具调用。"""
    dao = CardDAO(db_path)
    try:
        return _handle(tool_name, args, dao)
    finally:
        dao.close()


def _handle(tool_name: str, args: dict, dao: CardDAO) -> str:
    if tool_name == "mirror_cards":
        cards = dao.list_cards(
            subject="kian",
            status=args.get("status"),
            kind=args.get("kind"),
            limit=args.get("limit", 10),
        )
        if not cards:
            return "镜子里没有卡。"

        lines = []
        for c in cards:
            evidence = json.loads(c["evidence"]) if isinstance(c["evidence"], str) else c["evidence"]
            evidence_count = len(evidence)
            lines.append(
                f"[{c['id']}] {c['kind']} | {c['status']} | "
                f"{c['claim'][:60]} | {evidence_count}条证据 | "
                f"复检{c['recur_count']}次 | {c['created_at'][:10]}"
            )
        return "\n".join(lines)

    elif tool_name == "mirror_card_mark":
        card = dao.get_card(args["card_id"])
        if not card:
            return f"找不到卡 {args['card_id']}"

        if args["action"] == "processed":
            dao.process_card(args["card_id"])
            return f"卡 {args['card_id']} 已接住。这个观察记下了。"
        elif args["action"] == "dismissed":
            dao.dismiss_card(args["card_id"])
            return f"卡 {args['card_id']} 已划掉。这不是你，它不会再回来。"
        else:
            return f"未知动作：{args['action']}"

    elif tool_name == "mirror_next_card":
        card = pick_card_to_surface(dao, subject="kian")
        if card is None:
            return "现在没有卡可以递。可能还在 48 小时冷却中，或者没有待递的卡。"

        dao.surface_card(card["id"])
        mark_card_surfaced()
        return format_card_for_ai(card)

    elif tool_name == "rings_list":
        rings = dao.list_rings(args["file_path"], args.get("limit", 10))
        if not rings:
            return f"「{args['file_path']}」还没有年轮。"

        lines = [f"「{args['file_path']}」的年轮（{len(rings)} 环）："]
        for r in rings:
            lines.append(f"  [{r['id']}] {r['created_at'][:19]} | hash:{r['content_hash']}")
        return "\n".join(lines)

    elif tool_name == "rings_read":
        ring = dao.get_ring(args["ring_id"])
        if not ring:
            return f"找不到环 {args['ring_id']}"
        return f"=== 年轮 #{ring['id']} | {ring['file_path']} | {ring['created_at'][:19]} ===\n\n{ring['content']}"

    return f"未知工具：{tool_name}"
