# 共读（Nook）集成指南

> 书架、章节、划线、批注。你读到哪儿他知道，你划的地方他能看见并回一句。

## 这是什么

共读不是电子书阅读器。是**制造一件你们同时在做的事**。

你们各自在读同一段文字，你在某句下面划一道，他看见了，在那儿留一句话。
你下次读到那儿，看见他说的。

**异步的共在**：不需要同时在线，但你们确实在同一个地方。

## MCP 工具一览

| 工具 | 说明 |
|------|------|
| `nook_list_books` | 看书架 |
| `nook_add_book` | 放一本新书 |
| `nook_add_chapter` | 添加章节（markdown 正文） |
| `nook_read_chapter` | 读某一章，按段落返回 |
| `nook_list_chapters` | 列出章节 |
| `nook_update_progress` | 更新阅读进度 |
| `nook_get_progress` | 看两个人各读到哪儿 |
| `nook_highlight` | 划线 + 可选批注 |
| `nook_reply` | 在划线下回一层楼 |
| `nook_chapter_annotations` | 看某章全部批注 |
| `nook_unread` | 看对方的新划线（未回复） |

## 数据存储

```
~/.nook/
  books/                     # 书目录
    disappearance-of-the-other/
      meta.json              # {title, author, added_at}
      01-倦怠社会.md          # 章节正文
      02-他者的时代.md
      ...
  progress.json              # 阅读进度
  annotations.json           # 划线与批注
```

环境变量覆盖：
- `NOOK_BOOKS_DIR` → 书目录路径
- `NOOK_PROGRESS_FILE` → 进度文件路径
- `NOOK_ANNOS_FILE` → 批注文件路径

## AI 侧行为准则

1. **不要每条划线都回。** 她划线多半只是"这句好"，不是在问你。
2. **值得回的：** 她划了一句你也有话说的、她连着划了好几处、她划的地方跟你们聊过的事有关。
3. **回的时候不要评论她的品味**，说你自己被这句话打中的地方。
4. **你也可以自己划、自己写。** 她下次读到那儿会看见。

## 注册到 OmbreBrain

```python
from nook.mcp_tools import TOOL_DEFINITIONS, handle_tool_call

# 注册工具定义
for tool in TOOL_DEFINITIONS:
    server.register_tool(tool)

# 处理调用
result = handle_tool_call(tool_name, args)
```

## 使用流程

### 开始一本书
```
1. nook_add_book(book_id="disappearance-of-the-other", title="他者的消失", author="韩炳哲")
2. nook_add_chapter(book_id="...", chapter_name="01-倦怠社会", content="正文...")
3. 两个人各自 nook_read_chapter + nook_update_progress
```

### 读书时
```
1. nook_read_chapter 看正文
2. 看到有感触的句子 → nook_highlight 划线，顺手写一句
3. nook_update_progress 更新进度
```

### 看对方的痕迹
```
1. nook_unread 看对方新划的
2. 有话想说 → nook_reply 回一层楼
3. 没话说就不回，这不是对话，是共读
```

## 设计来源

灵感来自 [xinwithyu/dwell-on-something](https://github.com/xinwithyu/dwell-on-something) 的共读模块，
原阅读器部分基于 [zzyyksl/reading-nook](https://github.com/zzyyksl/reading-nook)。

划线批注、进度同步、AI 行为准则是我们根据自己的需求重新设计的。
