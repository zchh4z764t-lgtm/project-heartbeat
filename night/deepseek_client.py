"""
DeepSeek API 调用层。

环境变量 DEEPSEEK_API_KEY 必须配好。
投影引擎用 deepseek-chat，temp 0.1，json_object 模式。
"""

import json
import os
import urllib.request
import urllib.error

DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"


def _get_api_key() -> str:
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        raise RuntimeError(
            "DEEPSEEK_API_KEY 未配置。"
            "在 claude.ai/code 环境设置的 Environment variables 里加一行 "
            "DEEPSEEK_API_KEY=你的key"
        )
    return key


def call_deepseek(
    system: str,
    user: str,
    model: str = "deepseek-chat",
    temperature: float = 0.1,
    response_format: dict | None = None,
    max_tokens: int = 2048,
) -> str:
    """
    调用 DeepSeek API，返回 assistant 的文本回复。

    Raises:
        RuntimeError: API key 缺失或请求失败
    """
    api_key = _get_api_key()

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }

    if response_format:
        payload["response_format"] = response_format

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(
        DEEPSEEK_API_URL,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"DeepSeek API {e.code}: {err_body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"DeepSeek API 连接失败: {e.reason}") from e

    choices = data.get("choices", [])
    if not choices:
        raise RuntimeError(f"DeepSeek API 返回空 choices: {json.dumps(data, ensure_ascii=False)[:300]}")

    return choices[0]["message"]["content"]
