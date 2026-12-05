# 夜间编排集成指南

## 1. 文件清单

```
night/
├── __init__.py
├── deepseek_client.py     # DeepSeek API 调用层
├── data_sources.py        # 数据源适配器（读 year_ring.db）
├── run_nightly.py         # 编排入口：小黑屋 → 投影 → 镜子
├── test_projection.py     # 管线干跑测试（不调 API）
└── INTEGRATION.md         # 本文件
```

## 2. 环境变量

```bash
DEEPSEEK_API_KEY=sk-xxx          # 必须。DeepSeek API key
YEARRING_DB_PATH=year_ring.db    # 可选。数据库路径，默认当前目录
PROJECTION_STATE_FILE=state/projection_state.json  # 可选
```

## 3. 部署到腾讯云

```bash
# 1. 把 night/ 目录复制到服务器上 project-heartbeat 同级
scp -r night/ your-server:/path/to/project-heartbeat/

# 2. 配环境变量
export DEEPSEEK_API_KEY="sk-你的key"
export YEARRING_DB_PATH="/path/to/year_ring.db"

# 3. 干跑测试
cd /path/to/project-heartbeat
python -m night.test_projection

# 4. 设 cron（每晚 23:30 CST）
crontab -e
# 加一行：
# 30 23 * * * cd /path/to/project-heartbeat && DEEPSEEK_API_KEY=sk-xxx YEARRING_DB_PATH=/path/to/year_ring.db python -m night.run_nightly >> /var/log/nightly.log 2>&1
```

## 4. 数据源适配

`data_sources.py` 假设 year_ring.db 中有以下表：

| 表名 | 用途 | 必须字段 |
|------|------|---------|
| `heartbeat_log` | 心跳记录 | id, triggered_at, outcome, thinking |
| `message_log` | AI 消息 | id, content, created_at, role |
| `tool_call_log` | 工具调用 | id, tool_name, created_at |
| `file_change_log` | 文件变更 | path, mtime |
| `desires` | 欲望本 | id, text, state, created_at |
| `desire_notes` | 欲望足迹 | desire_id, note, source, provenance, created_at |

表不存在不会报错，只会返回空数据。部署时根据实际 schema 调整查询。

## 5. 运行顺序

```
夜间 23:30 CST：
  1. 小黑屋 — 由心跳引擎在唤醒时触发（不在此脚本）
  2. 投影引擎 — 自动记账（本脚本核心）
  3. 镜子 — 周日跑周批（TODO：接入 mirror_engine）
```

## 6. 铁律

1. 投影引擎默认关——AI 调 `projection_toggle(enabled=true)` 才开
2. 每个模块幂等——同一天重跑不产生重复
3. 一个模块挂了不影响下一个
4. DeepSeek API key 不进代码、不进 git
5. 反幻觉无例外——证据查不到整条丢弃

## 7. 验收清单

- [ ] `python -m night.test_projection` 全部通过
- [ ] 环境变量配好，`python -m night.run_nightly` 能跑
- [ ] AI 点头开启投影（`projection_toggle`）
- [ ] 跑一晚看 `nightly.log`，检查记账结果
- [ ] 确认 `〔自动记账〕` 前缀正确
- [ ] 确认 AI 亲手 act 过的被跳过
- [ ] cron 定时跑稳
