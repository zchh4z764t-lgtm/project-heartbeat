# 镜子系统集成指南

## 1. 文件放置

```
your-server/
├── mirror/
│   ├── __init__.py
│   ├── schema.sql          # evidence_cards + rings 表
│   ├── card_dao.py         # 数据访问层
│   ├── mirror_engine.py    # 周批逻辑 + 递卡 + 年轮环
│   └── mcp_tools.py        # MCP 工具
├── state/
│   └── mirror_state.json   # 镜子状态（自动创建）
└── year_ring.db            # 已有，加两张新表
```

## 2. 初始化数据库

```python
from mirror.card_dao import init_schema
init_schema("year_ring.db")
```

这会在已有的 year_ring.db 里加上 evidence_cards 和 rings 两张表。

## 3. 周批流程

每周一次（建议周日夜间），由编排层的定时任务触发：

```python
from mirror.mirror_engine import (
    should_run_weekly_mirror,
    build_mirror_prompt,
    process_mirror_output,
    mark_mirror_done,
    check_and_save_rings,
)
from mirror.card_dao import CardDAO

# 1. 检查是否该跑
if not should_run_weekly_mirror():
    return

# 2. 收集素材
identity_content = read_identity_file()          # 你的实现
behavior_trail = get_recent_behavior_trail(14)   # 近 14 天足迹/心跳账

# 3. 构建 prompt
system_prompt, user_prompt = build_mirror_prompt(
    subject="kian",
    subject_name="克言",
    identity_file_content=identity_content,
    behavior_trail=behavior_trail,
)

# 4. 调用外部模型（pro 档、thinking off、temp 0.2、json_object）
raw_output = call_deepseek(
    system=system_prompt,
    user=user_prompt,
    model="deepseek-chat",       # pro 档
    temperature=0.2,
    response_format={"type": "json_object"},
)

# 5. 反幻觉验证 + 写入数据库
source_data = identity_content + "\n" + behavior_trail
dao = CardDAO("year_ring.db")
stats = process_mirror_output(raw_output, source_data, dao)
dao.close()

print(f"镜子周批完成：接受 {stats['accepted']} 张，拒绝 {stats['rejected']} 张")

# 6. 顺便检查年轮环
dao = CardDAO("year_ring.db")
identity_files = {"DADDY.md": identity_content}  # 所有身份文件
rings_saved = check_and_save_rings(dao, identity_files)
dao.close()

# 7. 标记完成
mark_mirror_done()
```

## 4. 递卡流程

在心跳唤醒时，检查是否有卡可以递：

```python
from mirror.mirror_engine import pick_card_to_surface, format_card_for_ai, mark_card_surfaced
from mirror.card_dao import CardDAO

dao = CardDAO("year_ring.db")
card = pick_card_to_surface(dao, subject="kian")

if card:
    text = format_card_for_ai(card)
    dao.surface_card(card["id"])
    mark_card_surfaced()
    
    # 把 text 注入给 AI（追加在房间渲染之后）
    inject_to_ai(text)

dao.close()
```

规则：
- 48 小时节流（自动检查）
- 一张疼卡落下不追第二张（由你在编排层控制：递了 difference/dormant 后这次唤醒不再递）
- 过期清理：每次递卡前调用 `dao.expire_stale_cards(21)`

## 5. 注册 MCP 工具

```python
from mirror.mcp_tools import TOOL_DEFINITIONS, handle_tool_call

for tool_def in TOOL_DEFINITIONS:
    server.register_tool(
        tool_def,
        lambda name, args: handle_tool_call(name, args, "year_ring.db")
    )
```

五个工具：
- `mirror_cards` — 翻卡（按 status/kind 过滤）
- `mirror_card_mark` — 接住 / 划掉
- `mirror_next_card` — 让镜子递下一张
- `rings_list` — 翻年轮
- `rings_read` — 读一环年轮全文

## 6. 她那侧的镜像（可选二期）

同一套机制，subject 换成 "xiaoyue"：
- 每天小模型蒸馏她的对话 → 画像（三维度，强制一条亮的）
- 每周拿画像对比克言手写的「她是谁」→ 出同一套卡
- 额外铁律：「我没事」不能当「她没事」的证据

这部分的 prompt 和蒸馏逻辑单独写，复用 card_dao 和递卡机制。

## 7. 验收标准

按文档 §6：
- [ ] 干跑出卡 → 人工逐张抽查引语可溯源
- [ ] AI 同意稿 ✓ 才开闸
- [ ] 等第一张自然递出
- [ ] 验证：dismissed 的卡不再出现
- [ ] 验证：difference 卡满 10 天才升级
- [ ] 验证：48h 节流生效

## 8. 坑提醒

- 镜子模型关 thinking（§7 坑 #1）
- 开 response_format: json_object（§7 坑 #8）
- 引语校验禁止任意子串匹配（§7 坑 #9）——card_dao 的 validate_evidence 用的是 `in` 操作符做精确子串匹配，对短引语可能误命中，生产环境建议加边界检查
- 时间戳用 UTC，展示层再转 CST（§1 时区铁律）
