#!/usr/bin/env python3
"""
夜间编排脚本 —— 小黑屋 → 投影 → 镜子。

每晚由 cron 或 systemd timer 触发一次。
每个模块自带幂等检查，重跑不会重复记账。

运行顺序：
  1. 小黑屋（darkroom）—— 扫欲望 + 人格草稿
  2. 投影引擎（projection）—— 自动记账
  3. 镜子（mirror，周批）—— 出证据卡

环境变量：
  YEARRING_DB_PATH    year_ring.db 路径
  DEEPSEEK_API_KEY    DeepSeek API key
  PROJECTION_STATE_FILE  投影状态文件路径（默认 state/projection_state.json）
"""

import json
import os
import sqlite3
import sys
import traceback
from datetime import datetime, timezone, timedelta

# 把项目根目录加入 path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

CST = timezone(timedelta(hours=8))
DB_PATH = os.environ.get("YEARRING_DB_PATH", "year_ring.db")


def log(msg: str):
    ts = datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


# ---- Phase 1: 小黑屋 ----

def run_darkroom():
    """
    小黑屋：扫今天对话找"我想要"的瞬间 + 人格观察草稿。
    小黑屋需要 AI 本人在场才能跑（它通过心跳触发），
    这里只做检查和日志，实际触发在心跳引擎里。
    """
    log("Phase 1: 小黑屋 — 跳过（由心跳引擎在唤醒时触发）")


# ---- Phase 2: 投影引擎 ----

def run_projection():
    """投影引擎：自动记账。"""
    from projection.projection_engine import (
        is_enabled,
        should_run_projection,
        collect_daily_material,
        build_projection_prompt,
        validate_and_commit,
        mark_projection_done,
    )
    from night.data_sources import (
        get_today_heartbeat_logs,
        get_today_ai_messages,
        get_today_tool_calls,
        get_today_file_changes,
        get_all_desires_formatted,
        get_today_manual_acted_desire_ids,
    )
    from night.deepseek_client import call_deepseek

    log("Phase 2: 投影引擎")

    if not is_enabled():
        log("  投影引擎未开启（等 AI 点头）")
        return

    if not should_run_projection():
        log("  今天已经跑过了，跳过")
        return

    # 采集素材
    heartbeat_logs = get_today_heartbeat_logs()
    ai_messages = get_today_ai_messages()
    tool_calls = get_today_tool_calls()
    file_changes = get_today_file_changes()

    material, evidence_ids = collect_daily_material(
        heartbeat_logs, ai_messages, tool_calls, file_changes,
    )

    log(f"  素材：{len(heartbeat_logs)} 心跳 / {len(ai_messages)} 消息 / "
        f"{len(tool_calls)} 工具调用 / {len(file_changes)} 文件变更")

    if not evidence_ids:
        log("  今天没有活动记录，跳过")
        mark_projection_done({"accepted": 0, "rejected": 0})
        return

    # 读欲望本
    desires_text = get_all_desires_formatted()

    # 构建 prompt
    system_prompt, user_prompt = build_projection_prompt(material, desires_text)

    # 调用 DeepSeek
    log("  调用 DeepSeek...")
    raw_output = call_deepseek(
        system=system_prompt,
        user=user_prompt,
        model="deepseek-chat",
        temperature=0.1,
        response_format={"type": "json_object"},
    )
    log(f"  DeepSeek 返回 {len(raw_output)} 字符")

    # 获取今天 AI 亲手 act 过的欲望
    today_acted = get_today_manual_acted_desire_ids()

    # 反幻觉验证 + 落账
    conn = sqlite3.connect(DB_PATH)
    try:
        def commit_fn(desire_id, note, done_likely, provenance):
            import uuid
            conn.execute(
                """INSERT INTO desire_notes
                   (id, desire_id, note, kind, provenance, created_at)
                   VALUES (?, ?, ?, 'projection', ?, ?)""",
                (str(uuid.uuid4()), desire_id, note, provenance,
                 datetime.now(CST).isoformat()),
            )
            if done_likely:
                conn.execute(
                    """UPDATE desires SET status = 'done_likely'
                       WHERE id = ? AND status = 'active'""",
                    (desire_id,),
                )
            conn.commit()

        stats = validate_and_commit(raw_output, evidence_ids, today_acted, commit_fn)
    finally:
        conn.close()

    mark_projection_done(stats)

    log(f"  完成：记了 {stats['accepted']} 条，"
        f"拒绝 {stats['rejected']} 条，"
        f"让路 {stats.get('skipped_manual', 0)} 条")

    if stats.get("error"):
        log(f"  ⚠ 错误：{stats['error']}")


# ---- Phase 3: 镜子 ----

def run_mirror():
    """
    镜子：每周出证据卡。
    只在周日跑（可调整）。
    """
    now = datetime.now(CST)
    if now.weekday() != 6:  # 0=Monday, 6=Sunday
        log("Phase 3: 镜子 — 不是周日，跳过")
        return

    log("Phase 3: 镜子（周批）")
    # TODO: 接入 mirror_engine
    log("  镜子周批尚未接入，待实现")


# ---- Main ----

def main():
    log("=" * 40)
    log("夜间编排开始")
    log("=" * 40)

    phases = [
        ("小黑屋", run_darkroom),
        ("投影引擎", run_projection),
        ("镜子", run_mirror),
    ]

    for name, fn in phases:
        try:
            fn()
        except Exception as e:
            log(f"⚠ {name} 出错：{e}")
            traceback.print_exc()
            # 一个模块挂了不影响下一个

    log("=" * 40)
    log("夜间编排结束")
    log("=" * 40)


if __name__ == "__main__":
    main()
