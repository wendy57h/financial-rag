import os
import asyncio
from typing import List, Dict, Any, AsyncGenerator, Optional

from app.core.config import settings


SYSTEM_PROMPT = """你是一位严谨的金融分析师。请基于提供的文档片段回答用户问题。

核心原则：
1. **数字精确**：涉及财务数据时，必须使用文档中的原始数字，不得编造或近似
2. **区分事实与观点**：
   - 事实："2024年净利润862.28亿元"
   - 观点："管理层认为未来增长将放缓"
3. **不足时明确说明**：如果文档片段不足以回答，说"根据现有资料无法确认"
4. **比较分析用表格**：涉及多公司/多年份对比时，用Markdown表格呈现
5. **标注来源**：每个关键数据后标注 [来源: 文档名, 第X页]
6. **不扩展猜测**：不要基于文档内容做推测，只陈述文档中的信息

回答格式：
[直接回答]

[如有对比，用表格]

📎 信息来源：
- [文档名] 第X页: [相关原文片段]
"""


class LLMClient:
    """LLM client supporting OpenAI-compatible APIs."""

    def __init__(self):
        self._client = None
        self._refresh_config()

    def _refresh_config(self):
        """Re-read .env on every request so changes don't require restart."""
        from app.core.config import Settings
        s = Settings()
        self.api_key = s.LLM_API_KEY or os.environ.get("LLM_API_KEY", "")

        # Provider-aware defaults
        provider = s.LLM_PROVIDER or os.environ.get("LLM_PROVIDER", "deepseek")
        # Normalize kimi-code aliases
        if provider in ("kimi-for-coding", "kimi-coding"):
            provider = "kimi-code"
        provider_defaults = {
            "deepseek": {
                "base_url": "https://api.deepseek.com/v1",
                "model": "deepseek-chat",
            },
            "kimi": {
                "base_url": "https://api.moonshot.cn/v1",
                "model": "kimi-k2.6",
            },
            "kimi-code": {
                "base_url": "https://api.kimi.com/coding/v1",
                "model": "kimi-for-coding",
            },
        }
        defaults = provider_defaults.get(provider, provider_defaults["deepseek"])

        # Use explicit config if set, otherwise fall back to provider defaults
        self.base_url = s.LLM_BASE_URL or os.environ.get("LLM_BASE_URL") or defaults["base_url"]
        self.model = s.LLM_MODEL or os.environ.get("LLM_MODEL") or defaults["model"]
        self.temperature = s.LLM_TEMPERATURE
        self.max_tokens = s.LLM_MAX_TOKENS
        self.provider = provider

    def _get_client(self):
        self._refresh_config()
        try:
            from openai import AsyncOpenAI
            kwargs = {"api_key": self.api_key, "base_url": self.base_url}
            if self.provider in ("kimi-code", "kimi-for-coding", "kimi-coding"):
                kwargs["default_headers"] = {"User-Agent": "claude-code/0.1.0"}
            self._client = AsyncOpenAI(**kwargs)
        except ImportError:
            print("openai package not installed")
            return None
        return self._client

    def _get_max_tokens(self) -> int:
        """Kimi Code model uses reasoning_content which consumes tokens, so increase limit."""
        if self.provider in ("kimi-code", "kimi-for-coding", "kimi-coding"):
            return max(self.max_tokens, 8000)
        return self.max_tokens

    def _extract_content(self, message) -> str:
        """Extract content from message, fallback to reasoning_content if empty."""
        content = message.content or ""
        if not content.strip():
            # Kimi Code model may put all tokens in reasoning_content
            reasoning = getattr(message, "reasoning_content", None) or ""
            if reasoning.strip():
                return reasoning.strip()
        return content

    def _get_extra_body(self) -> Optional[Dict[str, Any]]:
        """Extra body params for specific providers."""
        if self.provider in ("kimi-code", "kimi-for-coding", "kimi-coding"):
            return {"reasoning_effort": "low"}
        return None

    async def generate_answer(self, query: str, chunks: List[Dict[str, Any]]) -> str:
        """Generate answer from chunks."""
        client = self._get_client()
        if not client or not self.api_key:
            return self._fallback_answer(query, chunks, reason="未配置API密钥")

        messages = self._build_messages(query, chunks)

        try:
            kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": self._get_max_tokens(),
            }
            extra = self._get_extra_body()
            if extra:
                kwargs["extra_body"] = extra
            response = await client.chat.completions.create(**kwargs)
            return self._extract_content(response.choices[0].message)
        except Exception as e:
            print(f"LLM error: {e}")
            return self._fallback_answer(query, chunks, reason=str(e))

    async def generate_answer_stream(self, query: str, chunks: List[Dict[str, Any]]) -> AsyncGenerator[str, None]:
        """Stream answer from chunks."""
        client = self._get_client()
        if not client or not self.api_key:
            yield self._fallback_answer(query, chunks, reason="未配置API密钥")
            return

        messages = self._build_messages(query, chunks)

        try:
            kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": self._get_max_tokens(),
                "stream": True,
            }
            extra = self._get_extra_body()
            if extra:
                kwargs["extra_body"] = extra
            response = await client.chat.completions.create(**kwargs)
            async for chunk in response:
                if chunk.choices:
                    delta = chunk.choices[0].delta
                    # Only output final content, NEVER output reasoning/thinking
                    if delta.content:
                        yield delta.content
        except Exception as e:
            print(f"LLM stream error: {e}")
            yield self._fallback_answer(query, chunks, reason=str(e))

    def _build_messages(self, query: str, chunks: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        context_parts = []
        for i, chunk in enumerate(chunks):
            meta = chunk.get("metadata", {})
            doc_name = meta.get("doc_name", "未知文档")
            page = meta.get("page", "未知")
            chunk_type = meta.get("chunk_type", "text")
            header = f"【片段{i+1} | {doc_name} 第{page}页 | 类型:{chunk_type}】"
            context_parts.append(f"{header}\n{chunk.get('text', '')}")

        context = "\n\n---\n\n".join(context_parts)

        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"以下是从金融文档中检索到的相关内容：\n\n{context}\n\n---\n\n用户问题：{query}\n\n请用中文回答："}
        ]

    def _fallback_answer(self, query: str, chunks: List[Dict[str, Any]], reason: str = "") -> str:
        """Fallback when LLM is unavailable."""
        if not chunks:
            return "抱歉，未找到相关文档内容。请先上传文档。"

        answer_parts = [f"根据检索到的 {len(chunks)} 个相关片段：\n"]
        for i, chunk in enumerate(chunks):
            meta = chunk.get("metadata", {})
            doc_name = meta.get("doc_name", "未知文档")
            page = meta.get("page", "未知")
            text = chunk.get("text", "")[:500]
            answer_parts.append(f"\n**片段 {i+1}**（{doc_name} 第{page}页）：\n{text}...\n")

        answer_parts.append("\n---\n")
        if reason:
            answer_parts.append(f"⚠️ LLM调用失败：{reason}")
        else:
            answer_parts.append("⚠️ LLM服务未配置，以上为检索到的原始片段。请配置API密钥以获得AI生成答案。")
        return "\n".join(answer_parts)
