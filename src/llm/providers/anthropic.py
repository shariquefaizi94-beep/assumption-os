"""Anthropic LLM provider."""

import asyncio
from typing import Any

import structlog

from src.llm.base import LLMMessage, LLMProvider, LLMResponse

logger = structlog.get_logger()


class AnthropicProvider(LLMProvider):
    """Anthropic API provider (Claude models)."""
    
    def __init__(
        self,
        api_key: str,
        model: str = "claude-sonnet-4-20250514",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._client: Any = None
    
    @property
    def name(self) -> str:
        return "anthropic"
    
    @property
    def model(self) -> str:
        return self._model
    
    def _get_client(self) -> Any:
        """Lazy initialization of the Anthropic client."""
        if self._client is None:
            try:
                from anthropic import AsyncAnthropic
                
                self._client = AsyncAnthropic(api_key=self._api_key)
            except ImportError:
                raise ImportError(
                    "anthropic package not installed. Install with: pip install anthropic"
                )
        return self._client
    
    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Generate a completion using Anthropic API."""
        client = self._get_client()
        
        # Extract system message and convert others to Anthropic format
        system_message = ""
        anthropic_messages = []
        
        for m in messages:
            if m.role == "system":
                system_message = m.content
            else:
                anthropic_messages.append({
                    "role": m.role,
                    "content": m.content,
                })
        
        # If JSON mode requested, append instruction to system message
        if json_mode:
            system_message += "\n\nYou must respond with valid JSON only. No other text."
        
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": anthropic_messages,
            "max_tokens": max_tokens or 4096,
        }
        
        if system_message:
            kwargs["system"] = system_message
        
        # Anthropic uses 0-1 temperature scale
        kwargs["temperature"] = min(temperature, 1.0)
        
        logger.debug(
            "anthropic_request",
            model=self._model,
            messages_count=len(anthropic_messages),
            temperature=kwargs["temperature"],
        )
        
        response = await client.messages.create(**kwargs)
        
        # Extract content from response
        content = ""
        for block in response.content:
            if hasattr(block, "text"):
                content += block.text
        
        return LLMResponse(
            content=content,
            model=response.model,
            usage={
                "prompt_tokens": response.usage.input_tokens,
                "completion_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
            },
            finish_reason=response.stop_reason,
            raw_response=response,
        )
    
    async def complete_with_retry(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        json_mode: bool = False,
        max_retries: int = 3,
    ) -> LLMResponse:
        """Generate a completion with automatic retry."""
        last_error: Exception | None = None
        
        for attempt in range(max_retries):
            try:
                return await self.complete(
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                )
            except Exception as e:
                last_error = e
                logger.warning(
                    "anthropic_retry",
                    attempt=attempt + 1,
                    max_retries=max_retries,
                    error=str(e),
                )
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
        
        raise last_error or Exception("Unknown error during Anthropic completion")
