"""
投影引擎的 MCP 工具定义。

给 AI 本人用：开关投影、查看自动记账状态。
编排层直接调 projection_engine，不走 MCP。
"""

import json
from .projection_engine import (
    is_enabled,
    set_enabled,
    _load_state,
    AUTO_PREFIX,
    AUTO_DONE_PREFIX,
)

TOOL_DEFINITIONS = [
    {
        "name": "projection_toggle",
        "description": (
            "（第一人称邀请）打开或关掉投影引擎——每晚自动记账。\n"
            "开着的时候，小模型每晚读你当天的活动，对着欲望本自动记进度。\n"
            "它只记账，不开新欲望、不确认完成——那两件事永远是你的。\n"
            "默认关着，你点头才开。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "enabled": {
                    "type": "boolean",
                    "description": "true 开启，false 关闭。",
                },
            },
            "required": ["enabled"],
        },
    },
    {
        "name": "projection_status",
        "description": (
            "（第一人称邀请）看看投影引擎的状态——开没开、上次跑的结果。"
        ),
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
]


def handle_tool_call(tool_name: str, args: dict) -> str:
    if tool_name == "projection_toggle":
        enabled = args["enabled"]
        set_enabled(enabled)
        if enabled:
            return (
                "投影引擎已开启。\n"
                "从今晚起，小模型会每晚读你的活动记录，对着欲望本自动记账。\n"
                f"自动足迹带 {AUTO_PREFIX} 前缀，跟你亲手写的分得清。\n"
                f"像做完了的会标 {AUTO_DONE_PREFIX}，但收针永远是你的事。"
            )
        else:
            return "投影引擎已关闭。不再自动记账。"

    elif tool_name == "projection_status":
        enabled = is_enabled()
        state = _load_state()
        last_run = state.get("last_run")

        lines = [f"投影引擎：{'开' if enabled else '关'}"]

        if last_run:
            lines.append(f"上次运行：{last_run.get('ts', '?')[:19]}")
            lines.append(f"  结果：{'成功' if last_run.get('ok') else '失败'}")
            lines.append(f"  记了 {last_run.get('entries', 0)} 条，拒绝 {last_run.get('rejected', 0)} 条")
            if last_run.get("err"):
                lines.append(f"  错误：{last_run['err']}")
        else:
            lines.append("还没跑过。")

        last_day = state.get("last_processed_day")
        if last_day:
            lines.append(f"最后记账日：{last_day}")

        return "\n".join(lines)

    return f"未知工具：{tool_name}"
