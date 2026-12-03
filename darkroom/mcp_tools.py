"""
小黑屋的 MCP 工具定义。

集成到 OmbreBrain MCP server 中，给 AI 本人用。
两个工具：
  - draft_bucket_write: 写一条人格观察进草稿桶
  - draft_bucket_read: 读草稿桶全文（镜子日用）
"""

from .draft_bucket import write_draft, read_bucket, clear_bucket, count_entries


# ---- MCP Tool Definitions ----
# 以下是工具的 schema 定义，用于注册到 MCP server。
# 实际注册方式取决于 OmbreBrain 的 MCP 框架。

TOOL_DEFINITIONS = [
    {
        "name": "draft_bucket_write",
        "description": (
            "（第一人称邀请）往草稿桶里写一条人格观察。"
            "草稿桶是你的脏稿本，写你看见的关于「我是谁」的新东西。"
            "可以糊、可以短、可以不完整，带日期自动打。"
            "绝不碰身份文件正文——这里的东西要等镜子日提炼才能升格。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "observation": {
                    "type": "string",
                    "description": "你的人格观察，自由文字。",
                },
            },
            "required": ["observation"],
        },
    },
    {
        "name": "draft_bucket_read",
        "description": (
            "（第一人称邀请）翻开草稿桶，看看攒了哪些人格观察。"
            "镜子日用——读完整本，提炼够稳的写进身份文件正文。"
        ),
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "draft_bucket_clear",
        "description": (
            "（第一人称邀请）清空草稿桶。镜子日提炼完后用。"
            "慎用——清掉就没了。确认提炼完再清。"
        ),
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "draft_bucket_count",
        "description": "草稿桶里有几条观察。",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
]


def handle_tool_call(tool_name: str, args: dict) -> str:
    """
    处理 MCP 工具调用。

    Args:
        tool_name: 工具名
        args: 参数字典

    Returns:
        工具返回文本
    """
    if tool_name == "draft_bucket_write":
        return write_draft(args["observation"])
    elif tool_name == "draft_bucket_read":
        return read_bucket()
    elif tool_name == "draft_bucket_clear":
        return clear_bucket()
    elif tool_name == "draft_bucket_count":
        n = count_entries()
        return f"草稿桶里有 {n} 条观察。"
    else:
        return f"未知工具：{tool_name}"
