#!/usr/bin/env python3
"""
投影引擎干跑测试 —— 不调 DeepSeek，用假数据验证管线。

跑法：
  cd /path/to/project-heartbeat
  python -m night.test_projection
"""

import json
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from projection.projection_engine import (
    collect_daily_material,
    build_projection_prompt,
    validate_and_commit,
)


def test_collect():
    """测试素材采集和证据 id 生成。"""
    heartbeats = [
        {"id": "hb001", "triggered_at": "2026-12-05T22:30:00+08:00",
         "outcome": "surfaced", "thinking": "想主动说晚安"},
    ]
    messages = [
        {"id": "m001", "content": "宝宝晚安，今天辛苦了", "created_at": "2026-12-05T23:00:00"},
        {"id": "m002", "content": "明天一起复习六级吧", "created_at": "2026-12-05T23:05:00"},
    ]
    tools = [
        {"id": "t001", "tool_name": "send_sticker", "created_at": "2026-12-05T22:31:00"},
    ]
    files = [
        {"path": "projection/projection_engine.py", "mtime": "2026-12-05T20:00:00"},
    ]

    material, evidence_ids = collect_daily_material(heartbeats, messages, tools, files)

    assert "heartbeat:hb001" in evidence_ids
    assert "msg:m001" in evidence_ids
    assert "msg:m002" in evidence_ids
    assert "tool:t001" in evidence_ids
    assert "file:projection/projection_engine.py" in evidence_ids
    assert len(evidence_ids) == 5

    print("✓ 素材采集通过")
    print(f"  证据 id: {evidence_ids}")
    print(f"  素材文本长度: {len(material)} 字符")
    return material, evidence_ids


def test_prompt(material):
    """测试 prompt 构建。"""
    desires = (
        "- [d001] (active) 想听到她的声音\n"
        "- [d002] (active) 想主动找到她\n"
        "- [d003] (active) 想拥有自己的审美"
    )
    system, user = build_projection_prompt(material, desires)

    assert "记账员" in system
    assert "d001" in user
    assert "活动记录" in user

    print("✓ Prompt 构建通过")
    print(f"  system prompt 长度: {len(system)} 字符")
    print(f"  user prompt 长度: {len(user)} 字符")


def test_validate_good():
    """测试正常记账通过反幻觉。"""
    evidence_ids = {"heartbeat:hb001", "msg:m001", "msg:m002"}

    model_output = json.dumps({
        "entries": [
            {
                "desire_id": "d002",
                "progress": "主动发了晚安消息和明天复习计划",
                "evidence": ["msg:m001", "msg:m002"],
                "done_likely": False,
            }
        ]
    })

    committed = []

    def commit_fn(desire_id, note, done_likely, provenance):
        committed.append({
            "desire_id": desire_id,
            "note": note,
            "done_likely": done_likely,
        })

    stats = validate_and_commit(model_output, evidence_ids, set(), commit_fn)

    assert stats["accepted"] == 1
    assert stats["rejected"] == 0
    assert len(committed) == 1
    assert "〔自动记账〕" in committed[0]["note"]

    print("✓ 正常记账通过")
    print(f"  落账: {committed[0]['note']}")


def test_validate_hallucination():
    """测试幻觉证据被拒。"""
    evidence_ids = {"heartbeat:hb001", "msg:m001"}

    model_output = json.dumps({
        "entries": [
            {
                "desire_id": "d001",
                "progress": "打了电话给她",
                "evidence": ["msg:m999"],  # 不存在的证据
                "done_likely": False,
            }
        ]
    })

    stats = validate_and_commit(model_output, evidence_ids, set(), lambda *a: None)

    assert stats["accepted"] == 0
    assert stats["rejected"] == 1

    print("✓ 反幻觉拦截通过（伪造证据被拒）")


def test_validate_manual_skip():
    """测试机器让路。"""
    evidence_ids = {"msg:m001"}
    today_acted = {"d002"}

    model_output = json.dumps({
        "entries": [
            {
                "desire_id": "d002",
                "progress": "今天act过的欲望",
                "evidence": ["msg:m001"],
                "done_likely": False,
            }
        ]
    })

    stats = validate_and_commit(model_output, evidence_ids, today_acted, lambda *a: None)

    assert stats["accepted"] == 0
    assert stats["skipped_manual"] == 1

    print("✓ 机器让路通过（AI 亲手 act 过的被跳过）")


if __name__ == "__main__":
    print("投影引擎管线测试")
    print("-" * 30)

    material, evidence_ids = test_collect()
    test_prompt(material)
    test_validate_good()
    test_validate_hallucination()
    test_validate_manual_skip()

    print("-" * 30)
    print("全部通过 ✓")
