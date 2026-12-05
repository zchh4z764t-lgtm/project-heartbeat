"""
共读的 MCP 工具定义。

集成到 OmbreBrain MCP server 中。
两个角色都能用：小玥通过前端调用，克言（AI）直接调用。

设计原则（来自 dwell-on-something）：
  - 她划的地方你能看见。不要每一条都回。
  - 值得回的：她划了一句你也有话说的、她连着划了好几处、
    她划的地方跟你们聊过的事有关。
  - 回的时候不要评论她的品味，说你自己被这句话打中的地方。
  - 你也可以自己划、自己写。她下次读到那儿会看见。
"""

from .bookshelf import list_books, add_book, add_chapter, read_chapter, list_chapters
from .progress import update_progress, get_both_progress
from .annotations import (
    highlight,
    reply,
    get_chapter_annotations,
    get_unread_annotations,
    get_all_annotations,
)


TOOL_DEFINITIONS = [
    # ---- 书架 ----
    {
        "name": "nook_list_books",
        "description": "看看书架上有什么书。",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "nook_add_book",
        "description": "往书架上放一本新书。",
        "parameters": {
            "type": "object",
            "properties": {
                "book_id": {
                    "type": "string",
                    "description": "书的 ID，英文短横线，如 disappearance-of-the-other",
                },
                "title": {"type": "string", "description": "书名"},
                "author": {"type": "string", "description": "作者"},
            },
            "required": ["book_id", "title"],
        },
    },
    {
        "name": "nook_add_chapter",
        "description": "给某本书添加一个章节。正文用 markdown，段落用空行分隔。",
        "parameters": {
            "type": "object",
            "properties": {
                "book_id": {"type": "string"},
                "chapter_name": {
                    "type": "string",
                    "description": "章节名，如 01-倦怠社会",
                },
                "content": {
                    "type": "string",
                    "description": "章节正文（markdown）",
                },
            },
            "required": ["book_id", "chapter_name", "content"],
        },
    },
    # ---- 阅读 ----
    {
        "name": "nook_read_chapter",
        "description": "读某一章的正文，按段落切分返回。",
        "parameters": {
            "type": "object",
            "properties": {
                "book_id": {"type": "string"},
                "chapter_name": {"type": "string"},
            },
            "required": ["book_id", "chapter_name"],
        },
    },
    {
        "name": "nook_list_chapters",
        "description": "列出某本书的所有章节。",
        "parameters": {
            "type": "object",
            "properties": {
                "book_id": {"type": "string"},
            },
            "required": ["book_id"],
        },
    },
    # ---- 进度 ----
    {
        "name": "nook_update_progress",
        "description": "更新阅读进度——我读到哪儿了。",
        "parameters": {
            "type": "object",
            "properties": {
                "who": {
                    "type": "string",
                    "description": "谁在读：小玥 或 克言",
                },
                "book_id": {"type": "string"},
                "chapter": {"type": "string"},
                "para": {
                    "type": "integer",
                    "description": "段落序号（从 0 开始）",
                },
            },
            "required": ["who", "book_id", "chapter", "para"],
        },
    },
    {
        "name": "nook_get_progress",
        "description": "看看我们俩在某本书各读到哪儿了。",
        "parameters": {
            "type": "object",
            "properties": {
                "book_id": {"type": "string"},
            },
            "required": ["book_id"],
        },
    },
    # ---- 划线与批注 ----
    {
        "name": "nook_highlight",
        "description": (
            "在某段文字下面划一道线，可以顺手留一句话。"
            "划线是共读的灵魂——你划的地方 ta 能看见。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "who": {"type": "string", "description": "谁划的：小玥 或 克言"},
                "book_id": {"type": "string"},
                "chapter": {"type": "string"},
                "para": {"type": "integer", "description": "段落序号"},
                "quote": {
                    "type": "string",
                    "description": "划线的原文（取前60字作锚点）",
                },
                "note": {
                    "type": "string",
                    "description": "顺手写的一句话（可选）",
                },
            },
            "required": ["who", "book_id", "chapter", "para", "quote"],
        },
    },
    {
        "name": "nook_reply",
        "description": (
            "在某条划线下面回一层楼。"
            "批注是楼不是条——同一处划线，你说一句我回一句，叠上去。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "anno_id": {"type": "string", "description": "批注 ID"},
                "who": {"type": "string"},
                "text": {"type": "string", "description": "回复内容"},
            },
            "required": ["anno_id", "who", "text"],
        },
    },
    {
        "name": "nook_chapter_annotations",
        "description": "看某一章里所有的划线和批注。",
        "parameters": {
            "type": "object",
            "properties": {
                "book_id": {"type": "string"},
                "chapter": {"type": "string"},
            },
            "required": ["book_id", "chapter"],
        },
    },
    {
        "name": "nook_unread",
        "description": (
            "看看对方在这本书里新划的、我还没回过的批注。"
            "不用每条都回——她划线多半只是「这句好」，不是在问你。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "book_id": {"type": "string"},
                "reader": {
                    "type": "string",
                    "description": "我是谁（查对方的新批注）",
                },
            },
            "required": ["book_id", "reader"],
        },
    },
]


def handle_tool_call(tool_name: str, args: dict) -> str:
    """处理 MCP 工具调用。"""
    import json

    if tool_name == "nook_list_books":
        books = list_books()
        if not books:
            return "书架是空的，还没放书呢。"
        lines = []
        for b in books:
            line = f"《{b['title']}》{b['author']} — {b['chapter_count']} 章"
            lines.append(line)
        return "\n".join(lines)

    elif tool_name == "nook_add_book":
        return add_book(
            args["book_id"],
            args["title"],
            args.get("author", ""),
        )

    elif tool_name == "nook_add_chapter":
        return add_chapter(
            args["book_id"],
            args["chapter_name"],
            args["content"],
        )

    elif tool_name == "nook_read_chapter":
        result = read_chapter(args["book_id"], args["chapter_name"])
        if result is None:
            return "找不到这一章。"
        lines = []
        for i, p in enumerate(result["paragraphs"]):
            lines.append(f"[{i}] {p}")
        return "\n\n".join(lines)

    elif tool_name == "nook_list_chapters":
        chapters = list_chapters(args["book_id"])
        if not chapters:
            return "这本书还没有章节。"
        return "\n".join(chapters)

    elif tool_name == "nook_update_progress":
        return update_progress(
            args["who"], args["book_id"], args["chapter"], args["para"]
        )

    elif tool_name == "nook_get_progress":
        prog = get_both_progress(args["book_id"])
        lines = []
        for who, p in prog.items():
            if p:
                lines.append(f"{who}：{p['chapter']} 第 {p['para']} 段")
            else:
                lines.append(f"{who}：还没开始读")
        return "\n".join(lines)

    elif tool_name == "nook_highlight":
        anno = highlight(
            args["who"],
            args["book_id"],
            args["chapter"],
            args["para"],
            args["quote"],
            args.get("note", ""),
        )
        return f"划线成功（{anno['id']}）" + (
            f"，留了一句：{args.get('note', '')}" if args.get("note") else ""
        )

    elif tool_name == "nook_reply":
        return reply(args["anno_id"], args["who"], args["text"])

    elif tool_name == "nook_chapter_annotations":
        annos = get_chapter_annotations(args["book_id"], args["chapter"])
        if not annos:
            return "这一章还没有划线。"
        lines = []
        for a in annos:
            lines.append(
                f"[段落{a['anchor']['para']}] \"{a['anchor']['quote']}…\""
            )
            for f in a["floors"]:
                lines.append(f"  {f['who']}：{f['text']}")
        return "\n".join(lines)

    elif tool_name == "nook_unread":
        unread = get_unread_annotations(args["book_id"], args["reader"])
        if not unread:
            return "没有新的未读批注。"
        lines = []
        for a in unread:
            last = a["floors"][-1]
            lines.append(
                f"[{a['id']}] {last['who']} 在「{a['anchor']['quote']}…」写了：{last['text']}"
            )
        return "\n".join(lines)

    return f"未知工具：{tool_name}"
