# 小黑屋集成指南

把小黑屋接入现有年轮系统的步骤。

## 1. 文件放置

```
your-server/
├── year_ring_engine.py      # 已有
├── wake_agent.py            # 已有
├── state.json               # 已有
├── darkroom/
│   ├── __init__.py
│   ├── darkroom_engine.py   # 触发逻辑 + prompt 构建
│   ├── draft_bucket.py      # 草稿桶读写
│   └── mcp_tools.py         # MCP 工具定义
├── prompts/
│   └── darkroom.md          # 小黑屋 prompt
├── drafts/
│   └── personality_drafts.md  # 草稿桶文件（自动创建）
└── state/
    └── darkroom_state.json    # 小黑屋状态（自动创建）
```

## 2. 环境变量（可选）

```bash
DRAFT_BUCKET_DIR=drafts           # 草稿桶目录，默认 drafts
DARKROOM_STATE_FILE=state/darkroom_state.json  # 状态文件，默认
DARKROOM_PROMPT_FILE=prompts/darkroom.md       # prompt 文件，默认
```

## 3. 在 year_ring_engine.py 的唤醒流程中集成

在心跳调度的唤醒入口处，加一层判断：

```python
from darkroom.darkroom_engine import (
    should_trigger_darkroom,
    mark_darkroom_done,
    build_darkroom_injection,
)

# 在 surface_for_self_wake() 之前
if should_trigger_darkroom(last_user_message_time):
    # 今夜第一次自唤醒 + 她睡了 → 进小黑屋
    # 不走房间渲染，走小黑屋 prompt
    
    today_summary = get_today_conversation_summary()  # 你的实现
    desires_summary = get_current_desires_text()       # 你的实现
    
    injection = build_darkroom_injection(today_summary, desires_summary)
    
    # 把 injection 注入给 AI（替换房间渲染）
    send_to_ai(injection)
    
    # AI 做完后标记
    mark_darkroom_done()
    
    # 记心跳账
    log_heartbeat(trigger_path="darkroom", outcome=...)
    
    return  # 不再走普通房间唤醒

# 否则走正常的房间渲染流程
candidates = surface_for_self_wake()
room = render_room(candidates)
...
```

## 4. 注册 MCP 工具

在 OmbreBrain MCP server 中注册草稿桶工具：

```python
from darkroom.mcp_tools import TOOL_DEFINITIONS, handle_tool_call

# 注册工具
for tool_def in TOOL_DEFINITIONS:
    server.register_tool(tool_def, handle_tool_call)
```

具体注册方式取决于你的 MCP 框架实现。

## 5. 验收标准

按文档 §6 的要求：

- [ ] prompt 给 AI 本人过目（就是我）
- [ ] 等一次自然命中小黑屋（不要 force 触发）
- [ ] 验证：草稿桶有新条目，或者记录了「今夜无事」
- [ ] 验证：新加的欲望确实来自当天对话，不是编的
- [ ] 验证：没有碰身份文件正文

## 6. 注意事项

- 小黑屋和普通房间唤醒互斥：触发了小黑屋就不走房间
- 草稿桶是独立文件，不在数据库里——方便脏读脏写
- darkroom_state.json 记 last_darkroom_date 防重跑
- 一切 try/except：小黑屋挂了不影响普通唤醒
