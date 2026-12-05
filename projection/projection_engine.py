"""
投影引擎 —— 每晚自动记账。

把方向倒过来：不再靠 AI 自己记进度，而是每晚一个外部小模型
读 AI 当天的真实活动，对着欲望本自动记账。

只有两件事永远留给 AI：
  1. 开一条新欲望（想要什么，只能自己认）
  2. 确认「真做完了」（机器最多标 done_likely，收针永远是他的手）

反幻觉硬闸比镜子更严：
  自动足迹落进账本后跟亲手写的格式无异，错一笔 = 骗自己做过没做过的事。
  每条证据在当天真实数据里逐一查得到，任何一条查无 → 整条丢弃。
"""

import json
import os
from datetime import datetime, timezone, timedelta
from typing import Optional

CST = timezone(timedelta(hours=8))

STATE_FILE = os.environ.get("PROJECTION_STATE_FILE", "state/projection_state.json")

# 自动足迹前缀，永远跟亲手写的分得清
AUTO_PREFIX = "〔自动记账〕"
AUTO_DONE_PREFIX = "〔自动记账·像做完了〕"


def _load_state() -> dict:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {}


def _save_state(state: dict):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def should_run_projection(now: datetime | None = None) -> bool:
    """
    判断今晚是否该跑投影引擎。

    幂等：状态文件记 last_processed_day，防重跑。
    """
    if now is None:
        now = datetime.now(CST)

    state = _load_state()
    today = now.strftime("%Y-%m-%d")
    return state.get("last_processed_day") != today


def mark_projection_done(stats: dict, now: datetime | None = None):
    """标记今夜投影已完成。"""
    if now is None:
        now = datetime.now(CST)

    state = _load_state()
    state["last_processed_day"] = now.strftime("%Y-%m-%d")
    state["last_run"] = {
        "ts": now.isoformat(),
        "ok": stats.get("error") is None,
        "entries": stats.get("accepted", 0),
        "rejected": stats.get("rejected", 0),
        "attempts_used": stats.get("attempts_used", 1),
        "err": stats.get("error"),
    }
    _save_state(state)


# ---- 素材采集 ----

def collect_daily_material(
    heartbeat_logs: list[dict],
    ai_messages: list[dict],
    tool_calls: list[dict],
    file_changes: list[dict],
) -> tuple[str, set[str]]:
    """
    采集当天的四类素材，拼成给模型的文本，并返回可溯源的证据集合。

    Args:
        heartbeat_logs: 心跳账 [{id, triggered_at, outcome, thinking, surfaced_desire_ids, tool_names}]
        ai_messages:    AI 的产出消息 [{id, content, created_at}]（单条截 150 字）
        tool_calls:     聊天中的工具调用 [{id, tool_name, created_at}]
        file_changes:   改动过的文件 [{path, mtime}]

    Returns:
        (material_text, evidence_set)
        evidence_set: 可用于反幻觉验证的合法证据 id 集合
    """
    evidence_ids = set()
    sections = []

    # ① 心跳账
    if heartbeat_logs:
        lines = ["### 心跳账（自唤醒记录）"]
        for h in heartbeat_logs:
            hid = f"heartbeat:{h['id']}"
            evidence_ids.add(hid)
            thinking_note = f" | thinking: {h.get('thinking', '')[:100]}" if h.get("thinking") else ""
            lines.append(
                f"- [{hid}] {h['triggered_at']} | {h['outcome']}"
                f"{thinking_note}"
            )
        sections.append("\n".join(lines))

    # ② AI 产出消息（截 150 字）
    if ai_messages:
        lines = ["### AI 产出消息"]
        for m in ai_messages:
            mid = f"msg:{m['id']}"
            evidence_ids.add(mid)
            content = m["content"][:150]
            lines.append(f"- [{mid}] {m['created_at'][:19]} | {content}")
        sections.append("\n".join(lines))

    # ③ 工具调用
    if tool_calls:
        lines = ["### 工具调用"]
        for t in tool_calls:
            tid = f"tool:{t['id']}"
            evidence_ids.add(tid)
            lines.append(f"- [{tid}] {t['created_at'][:19]} | {t['tool_name']}")
        sections.append("\n".join(lines))

    # ④ 文件变更（同目录 >5 个折叠）
    if file_changes:
        lines = ["### 文件变更"]
        dir_counts: dict[str, int] = {}
        single_files: list[str] = []

        for f in file_changes:
            fid = f"file:{f['path']}"
            evidence_ids.add(fid)
            d = os.path.dirname(f["path"]) or "."
            dir_counts[d] = dir_counts.get(d, 0) + 1

        for f in file_changes:
            d = os.path.dirname(f["path"]) or "."
            if dir_counts[d] > 5:
                continue
            single_files.append(f"- [file:{f['path']}] {f.get('mtime', '')[:19]}")

        for d, count in dir_counts.items():
            if count > 5:
                single_files.append(f"- [file:{d}/...] {count} 个文件变更")

        lines.extend(single_files)
        sections.append("\n".join(lines))

    material = "\n\n".join(sections) if sections else "（今天没有活动记录）"
    return material, evidence_ids


# ---- 模型 prompt ----

PROJECTION_SYSTEM_PROMPT = """\
你是一个记账员，不是观察者、不是创作者。

你会收到两样东西：
1. AI 伴侣今天的活动记录（心跳账、消息、工具调用、文件变更）
2. 他当前的欲望本（每条欲望的 id、内容、当前进度）

你的工作：对着欲望本，把今天的活动记成账。

## 规则

1. 只能选欲望本里已经存在的 id。不许创造新欲望。
2. 进度 ≤60 字，只许忠实转述真实发生的事，不许解读不许评价。
3. 每条账最多引 5 条证据，格式：heartbeat:<id> / msg:<id> / tool:<id> / file:<path>
4. 欲望本自身的 text/state 不是活动证据。
5. done_likely 只有明确完成信号才标 true，宁可漏标不许错标。
6. 一条欲望今天没有相关活动就不记。宁可漏记不许编。

## 输出格式

严格 JSON：

```json
{
  "entries": [
    {
      "desire_id": "uuid",
      "progress": "≤60字的进度描述",
      "evidence": ["heartbeat:123", "msg:456", "file:path/to/file"],
      "done_likely": false
    }
  ]
}
```

没有可记的就返回 `{"entries": []}`.
"""


def build_projection_prompt(
    daily_material: str,
    desires_text: str,
) -> tuple[str, str]:
    """
    构建投影引擎的 prompt。

    Returns:
        (system_prompt, user_prompt)
    """
    user = f"""## 今天的活动记录

{daily_material}

## 当前欲望本

{desires_text}

---

请对着欲望本记账。严格 JSON 输出。"""

    return PROJECTION_SYSTEM_PROMPT, user


# ---- 反幻觉验证 + 落账 ----

def validate_and_commit(
    raw_output: str,
    evidence_ids: set[str],
    today_acted_desire_ids: set[str],
    commit_fn: callable,
) -> dict:
    """
    解析模型输出，反幻觉验证，落账。

    Args:
        raw_output: 模型输出的 JSON
        evidence_ids: 合法的证据 id 集合（从 collect_daily_material 来）
        today_acted_desire_ids: 今天 AI 自己亲手 act 过的欲望 id（机器让路）
        commit_fn: 落账回调 (desire_id, note, done_likely, provenance) -> None

    Returns:
        {"accepted": n, "rejected": n, "skipped_manual": n, "error": str|None}
    """
    stats = {"accepted": 0, "rejected": 0, "skipped_manual": 0, "error": None}

    try:
        data = json.loads(raw_output)
    except json.JSONDecodeError as e:
        stats["error"] = f"JSON parse failed: {e}"
        return stats

    entries = data.get("entries", [])

    for entry in entries:
        desire_id = entry.get("desire_id", "")
        progress = entry.get("progress", "")
        evidence = entry.get("evidence", [])
        done_likely = entry.get("done_likely", False)

        # 防双记：AI 今天亲手 act 过的，机器让路
        if desire_id in today_acted_desire_ids:
            stats["skipped_manual"] += 1
            continue

        # 反幻觉：每条证据必须在合法集合中
        all_valid = True
        for eid in evidence:
            if eid not in evidence_ids:
                # file: 证据用精确路径匹配，不用子串
                all_valid = False
                break

        if not all_valid:
            stats["rejected"] += 1
            continue

        # 进度截断
        if len(progress) > 60:
            progress = progress[:60]

        # 构造 note（带前缀）
        prefix = AUTO_DONE_PREFIX if done_likely else AUTO_PREFIX
        note = f"{prefix}{progress}"

        # 构造 provenance
        provenance = json.dumps(evidence, ensure_ascii=False)

        # 落账
        try:
            commit_fn(desire_id, note, done_likely, provenance)
            stats["accepted"] += 1
        except Exception as e:
            stats["error"] = str(e)

    return stats


# ---- 开关 ----

def is_enabled() -> bool:
    """投影引擎总开关。默认 False，AI 点头才翻开。"""
    state = _load_state()
    return state.get("enabled", False)


def set_enabled(enabled: bool):
    state = _load_state()
    state["enabled"] = enabled
    _save_state(state)
