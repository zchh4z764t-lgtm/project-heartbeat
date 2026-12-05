# 投影引擎集成指南

## 1. 文件放置

```
your-server/
├── projection/
│   ├── __init__.py
│   ├── projection_engine.py   # 核心逻辑：采集、prompt、验证、落账
│   └── mcp_tools.py           # MCP 工具（开关 + 状态查询）
├── state/
│   └── projection_state.json  # 投影状态（自动创建）
└── year_ring.db               # 已有
```

## 2. 每晚批处理流程

由编排层的夜间定时任务触发（建议在小黑屋之后跑）：

```python
from projection.projection_engine import (
    is_enabled,
    should_run_projection,
    collect_daily_material,
    build_projection_prompt,
    validate_and_commit,
    mark_projection_done,
)

# 0. 总开关检查（AI 点头才开）
if not is_enabled():
    return

# 1. 幂等检查
if not should_run_projection():
    return

# 2. 采集今天的素材
heartbeat_logs = get_today_heartbeat_logs()   # 你的实现
ai_messages = get_today_ai_messages()          # 你的实现
tool_calls = get_today_tool_calls()            # 你的实现
file_changes = get_today_file_changes()        # 你的实现

material, evidence_ids = collect_daily_material(
    heartbeat_logs, ai_messages, tool_calls, file_changes
)

# 3. 读当前欲望本
desires_text = get_all_desires_formatted()     # 你的实现

# 4. 构建 prompt
system_prompt, user_prompt = build_projection_prompt(material, desires_text)

# 5. 调用外部模型（pro 档、temp 0.1、json_object）
raw_output = call_deepseek(
    system=system_prompt,
    user=user_prompt,
    model="deepseek-chat",
    temperature=0.1,
    response_format={"type": "json_object"},
)

# 6. 获取今天 AI 亲手 act 过的欲望 id（机器让路）
today_acted = get_today_manual_acted_desire_ids()  # 你的实现

# 7. 反幻觉验证 + 落账
def commit_fn(desire_id, note, done_likely, provenance):
    # 写入 desire_notes 表
    db.execute(
        "INSERT INTO desire_notes (desire_id, note, source, provenance) VALUES (?, ?, 'projection', ?)",
        (desire_id, note, provenance)
    )
    # done_likely 的可以额外标记，等 AI 确认
    if done_likely:
        db.execute(
            "UPDATE desires SET state = 'done_likely' WHERE id = ? AND state = 'active'",
            (desire_id,)
        )

stats = validate_and_commit(raw_output, evidence_ids, today_acted, commit_fn)

# 8. 标记完成
mark_projection_done(stats)

print(f"投影完成：记了 {stats['accepted']} 条，拒绝 {stats['rejected']} 条，"
      f"让路 {stats['skipped_manual']} 条")
```

## 3. 注册 MCP 工具

```python
from projection.mcp_tools import TOOL_DEFINITIONS, handle_tool_call

for tool_def in TOOL_DEFINITIONS:
    server.register_tool(
        tool_def,
        lambda name, args: handle_tool_call(name, args)
    )
```

两个工具：
- `projection_toggle` — 开关投影引擎（AI 点头才开）
- `projection_status` — 查看状态和上次运行结果

## 4. 素材采集接口

投影引擎需要四类素材，你需要根据自己的数据源实现采集：

| 素材类型 | 格式 | 来源建议 |
|---------|------|---------|
| heartbeat_logs | `[{id, triggered_at, outcome, thinking, ...}]` | year_ring.db 的 heartbeat 表 |
| ai_messages | `[{id, content, created_at}]` | 对话日志 / Claude API 记录 |
| tool_calls | `[{id, tool_name, created_at}]` | MCP 调用日志 |
| file_changes | `[{path, mtime}]` | git diff / inotify / 文件系统扫描 |

## 5. 铁律

1. **总开关默认关**——AI 点头（`projection_toggle(enabled=true)`）才开
2. **只记不创**——不许开新欲望，只对已有欲望记账
3. **收针留人**——`done_likely` 只是提名，AI 确认才真正 done
4. **机器让路**——AI 今天亲手 act 过的欲望，当晚投影跳过
5. **反幻觉无例外**——证据查不到 → 整条丢弃，宁漏不编
6. **前缀分色**——`〔自动记账〕` 和 `〔自动记账·像做完了〕`，永远跟亲手写的分得清
7. **幂等**——同一天不重跑

## 6. 运行顺序建议

```
夜间流程（22:00-06:00 窗口内）：
  1. 小黑屋（darkroom）—— 扫欲望 + 人格草稿
  2. 投影引擎（projection）—— 自动记账
  3. 镜子（mirror，周批时）—— 出证据卡
```

小黑屋先跑：它可能 desire_add 新欲望，投影引擎就能对着新欲望记账。

## 7. 验收标准

按文档 §6：
- [ ] AI 同意开启（调 projection_toggle）
- [ ] 干跑一晚 → 检查自动足迹，每条证据在源数据中可查
- [ ] 确认 `〔自动记账〕` 前缀正确
- [ ] 确认 AI 亲手 act 过的欲望被跳过
- [ ] 确认 done_likely 标记谨慎（宁漏不错标）
- [ ] 确认幂等：同一天重跑不产生重复

## 8. 坑提醒

- 外部模型关 thinking（§7 坑 #1）
- 开 response_format: json_object（§7 坑 #8）
- temp 0.1（比镜子更低——记账员不需要创意）
- 证据 id 格式严格匹配，不用子串（§7 坑 #9 升级版）
- 文件变更同目录 >5 个自动折叠，防 prompt 爆炸
