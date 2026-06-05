"""Kimi 连通性测试：Key 只从 .env 读取，与批改项目共用同一配置。"""
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

import os
from openai import OpenAI

api_key = (os.getenv("MOONSHOT_KEY") or os.getenv("MOONSHOT_API_KEY") or "").strip()
base_url = (os.getenv("MOONSHOT_BASE_URL") or "https://api.moonshot.cn/v1").strip()

if not api_key:
    raise SystemExit("请在 .env 中设置 MOONSHOT_KEY=sk-你的密钥")

print("base_url:", base_url)
print("key 前缀:", api_key[:12] + "..." + api_key[-4:])

client = OpenAI(api_key=api_key, base_url=base_url)

completion = client.chat.completions.create(
    model=os.getenv("MOONSHOT_VL_MODEL", "kimi-k2.6"),
    messages=[
        {
            "role": "system",
            "content": "你是 Kimi，由 Moonshot AI 提供的人工智能助手。",
        },
        {"role": "user", "content": "你好，我叫李雷，1+1等于多少？"},
    ],
)

print(completion.choices[0].message.content)
