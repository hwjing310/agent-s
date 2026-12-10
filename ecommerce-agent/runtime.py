import logging
import os
from pathlib import Path
from knowledge import Encoder, KnowledgeIndex

ROOT = Path(__file__).resolve().parent
FRONT = ROOT / "data" / "frontend"


class LiveModel:
    def complete(self, messages, tools):
        from openai import OpenAI
        key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        if not key or key == "replace_with_your_key":
            raise ValueError("请配置生成模型密钥")
        with OpenAI(api_key=key, base_url="https://api.deepseek.com",
                    timeout=30.0, max_retries=0) as client:
            response = client.chat.completions.create(
                model=os.getenv("MODEL_NAME", "deepseek-flash"),
                messages=messages, tools=tools,
                extra_body={"thinking": {"type": "disabled"}}
            )
            logging.info("model_tokens=%s", response.usage.total_tokens
                         if response.usage else "unknown")
            return response.choices[0].message.model_dump(
                exclude_none=True, include={"role", "content", "tool_calls"})


def make_index():
    FRONT.mkdir(parents=True, exist_ok=True)
    encoder = Encoder(os.getenv("EMBED_MODEL", "BAAI/bge-small-zh-v1.5"),
                      os.getenv("EMBED_REVISION", ""))
    return KnowledgeIndex(FRONT / "chroma", "demo_shop", encoder)
