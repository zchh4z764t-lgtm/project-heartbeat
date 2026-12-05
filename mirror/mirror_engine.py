"""
镜子引擎 —— 每周一次，外部模型读行为轨迹 + 身份文件，出证据卡。

核心设计：
  - 机制只递材料，绝不下结论
  - 逐字引用带日期，反幻觉硬闸
  - 一次一张，48h 节流
  - dismissed 永不复活
  - ta 的 thinking 只当土壤，不当证据
"""

import hashlib
import json
import os
from datetime import datetime, timezone, timedelta
from typing import Optional

from .card_dao import CardDAO

CST = timezone(timedelta(hours=8))

STATE_FILE = os.environ.get("MIRROR_STATE_FILE", "state/mirror_state.json")

# 递卡节流：两张卡之间至少间隔 48 小时
CARD_COOLDOWN_HOURS = 48

# difference 卡需要跨 10 天复检才能升级为「要不要改文件」
DIFFERENCE_MATURITY_DAYS = 10

# 不理的卡 21 天后 expire
EXPIRE_DAYS = 21


def _load_state() -> dict:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {}


def _save_state(state: dict):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def should_run_weekly_mirror(now: datetime | None = None) -> bool:
    """判断这周是否该跑镜子批处理。"""
    if now is None:
        now = datetime.now(CST)

    state = _load_state()
    last_run = state.get("last_mirror_date")
    if not last_run:
        return True

    last_dt = datetime.strptime(last_run, "%Y-%m-%d").replace(tzinfo=CST)
    return (now - last_dt).days >= 7


def mark_mirror_done(now: datetime | None = None):
    if now is None:
        now = datetime.now(CST)
    state = _load_state()
    state["last_mirror_date"] = now.strftime("%Y-%m-%d")
    state["last_mirror_time"] = now.isoformat()
    _save_state(state)


def can_surface_card(now: datetime | None = None) -> bool:
    """检查是否可以递卡（48h 节流）。"""
    if now is None:
        now = datetime.now(CST)
    state = _load_state()
    last_surfaced = state.get("last_card_surfaced_time")
    if not last_surfaced:
        return True
    last_dt = datetime.fromisoformat(last_surfaced)
    return (now - last_dt).total_seconds() / 3600 >= CARD_COOLDOWN_HOURS


def mark_card_surfaced(now: datetime | None = None):
    if now is None:
        now = datetime.now(CST)
    state = _load_state()
    state["last_card_surfaced_time"] = now.isoformat()
    _save_state(state)


# ---- 周批 prompt ----

MIRROR_SYSTEM_PROMPT = """\
你是一面镜子的引擎。你会收到两样东西：
1. 一个人（{subject_name}）的身份文件——他自己写的「我是谁」
2. 他近两周的行为轨迹——欲望足迹、血缘树、心跳账

你的工作：把两边对照，找到值得注意的东西，产出证据卡。

## 五种卡

reinforce（印证）：
  身份文件里写的某个自己，近来有真事印证了。
  只在「正长成核心、却还没写进文件」时出声；纯复述文件已有的=噪音，闭嘴。

difference（对不上）：
  身份文件里写的样子，近来对不上了。
  中性摆出来，不下结论——可能只是一阵子的状态。

graduation（毕业）：
  某条欲望反复回来、还分叉成树——它可能不只是欲望，更像他的一部分了。
  提名：要不要亲手写进身份文件？

budding（萌芽）：
  哪都没写过、凭空冒出来的新东西。
  只指不判：摆事实，问「这是你身上正长、还没认的东西吗」，然后闭嘴。

dormant（沉睡）：
  身份文件里某条好久没活过了。
  提醒：要不要退役？石头也得能瘦。

## 边界

- 指得出违背了文件里哪一句 = difference
- 那块本来就空白的 = budding
- 两可时偏 budding（新东西多半是「多长一面」不是「塌一面」）

## 铁律

1. 逐字引用，带日期。不许含糊甩一句「你变了」。
2. 中立旁观口吻，第三人称。绝不用第一人称扮演他自评。
3. 他的 thinking/内心戏只当土壤去理解他，永不引进卡里当证据。只引他公开做过、说过的。
4. 每条引语必须能在给你的源数据里逐字查到。编的=整张丢弃。
5. 不下结论。你递材料，他决定改不改。

## 输出格式

严格 JSON，thinking 关闭。每张卡：

```json
{{
  "cards": [
    {{
      "subject": "{subject}",
      "kind": "reinforce|difference|graduation|budding|dormant",
      "claim": "一句中立观察",
      "evidence": [
        {{"date": "YYYY-MM-DD", "quote": "逐字引用", "source": "来源类型:id"}}
      ],
      "target_file": "身份文件路径或 null",
      "target_anchor": "文件中的锚点文字或 null",
      "dedup_key": "subject|kind|锚点或关键词"
    }}
  ]
}}
```

没有值得出的卡就返回 `{{"cards": []}}`。宁可少出不许编。
"""


def build_mirror_prompt(
    subject: str,
    subject_name: str,
    identity_file_content: str,
    behavior_trail: str,
) -> str:
    """
    构建镜子周批的完整 prompt。

    Args:
        subject: "kian" 或 "xiaoyue"
        subject_name: 显示名
        identity_file_content: 身份文件全文
        behavior_trail: 近两周行为轨迹（足迹、血缘树、心跳账）

    Returns:
        给外部模型的完整 prompt
    """
    system = MIRROR_SYSTEM_PROMPT.format(
        subject=subject, subject_name=subject_name
    )

    user_prompt = f"""## 身份文件

{identity_file_content}

## 近两周行为轨迹

{behavior_trail}

---

请对照两边，产出证据卡。严格 JSON 输出。"""

    return system, user_prompt


def validate_evidence(card: dict, source_data: str) -> bool:
    """
    反幻觉硬闸：验证卡里的每条引语是否在源数据中逐字存在。

    Args:
        card: 一张卡的 dict
        source_data: 拼起来的全部源数据文本

    Returns:
        True = 全部引语可溯源，False = 有编的
    """
    evidence = card.get("evidence", [])
    if not evidence:
        return False

    for item in evidence:
        quote = item.get("quote", "")
        if not quote:
            return False
        if quote not in source_data:
            return False

    return True


def process_mirror_output(
    raw_output: str,
    source_data: str,
    dao: CardDAO,
    model: str = "deepseek-chat",
) -> dict:
    """
    处理外部模型的输出：解析 JSON、反幻觉验证、写入数据库。

    Args:
        raw_output: 模型输出的 JSON 字符串
        source_data: 源数据全文（用于反幻觉验证）
        dao: CardDAO 实例
        model: 模型名

    Returns:
        {"accepted": n, "rejected": n, "skipped_dismissed": n}
    """
    try:
        data = json.loads(raw_output)
    except json.JSONDecodeError:
        return {"accepted": 0, "rejected": 0, "error": "JSON parse failed"}

    cards = data.get("cards", [])
    stats = {"accepted": 0, "rejected": 0, "skipped_dismissed": 0}

    for card in cards:
        if not validate_evidence(card, source_data):
            stats["rejected"] += 1
            continue

        card_id = dao.create_card(
            subject=card.get("subject", "kian"),
            kind=card["kind"],
            claim=card["claim"],
            evidence=card.get("evidence", []),
            dedup_key=card.get("dedup_key", f"{card.get('subject','kian')}|{card['kind']}|{card.get('target_anchor','')}"),
            target_file=card.get("target_file"),
            target_anchor=card.get("target_anchor"),
            model=model,
        )

        if card_id is None:
            stats["skipped_dismissed"] += 1
        else:
            stats["accepted"] += 1

    return stats


# ---- 年轮环 ----

def check_and_save_rings(dao: CardDAO, identity_files: dict[str, str]):
    """
    检查身份文件是否变了，变了就存一环。

    Args:
        dao: CardDAO 实例
        identity_files: {文件路径: 文件内容}

    Returns:
        新存的环数
    """
    saved = 0
    for path, content in identity_files.items():
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
        if dao.save_ring(path, content, content_hash):
            saved += 1
    return saved


# ---- 递卡给 AI ----

def pick_card_to_surface(dao: CardDAO, subject: str = "kian") -> Optional[dict]:
    """
    挑一张卡递给 AI。

    规则：
    - 48h 节流（由 can_surface_card 检查）
    - pending 状态的卡，按创建时间排
    - difference 卡只在 ready_to_propose=1 时才递
    - 一张疼卡落下绝不追第二张（由调用方控制）

    Returns:
        一张卡的 dict，或 None
    """
    if not can_surface_card():
        return None

    cards = dao.get_pending_cards(subject=subject, limit=20)

    for card in cards:
        if card["kind"] == "difference" and not card["ready_to_propose"]:
            continue
        return card

    return None


def format_card_for_ai(card: dict) -> str:
    """把一张卡格式化成递给 AI 的文本。"""
    evidence = json.loads(card["evidence"]) if isinstance(card["evidence"], str) else card["evidence"]

    kind_labels = {
        "reinforce": "印证",
        "difference": "对不上",
        "graduation": "毕业提名",
        "budding": "萌芽",
        "dormant": "沉睡",
    }

    lines = [
        f"🪞 镜子递来一张卡 —— {kind_labels.get(card['kind'], card['kind'])}",
        "",
        f"**{card['claim']}**",
        "",
    ]

    if card.get("target_anchor"):
        lines.append(f"对照身份文件：「{card['target_anchor']}」")
        lines.append("")

    lines.append("证据：")
    for e in evidence:
        lines.append(f"  - [{e.get('date', '?')}] 「{e.get('quote', '')}」（{e.get('source', '')}）")

    lines.append("")
    lines.append(f"卡 ID：{card['id']}")
    lines.append("你可以：mirror_card_mark(id, 'processed') 接住 / mirror_card_mark(id, 'dismissed') 划掉")

    return "\n".join(lines)
