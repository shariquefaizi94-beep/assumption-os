"""Ollama LLM provider for local models."""

import asyncio
from typing import Any

import structlog

from src.llm.base import LLMMessage, LLMProvider, LLMResponse

logger = structlog.get_logger()


class OllamaProvider(LLMProvider):
    """Ollama provider for local LLM inference."""
    
    def __init__(
        self,
        model: str = "llama3.1",
        base_url: str = "http://localhost:11434",
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._client: Any = None
    
    @property
    def name(self) -> str:
        return "ollama"
    
    @property
    def model(self) -> str:
        return self._model
    
    def _get_client(self) -> Any:
        """Lazy initialization of HTTP client."""
        if self._client is None:
            try:
                import httpx
                
                self._client = httpx.AsyncClient(
                    base_url=self._base_url,
                    timeout=120.0,  # Longer timeout for local inference
                )
            except ImportError:
                raise ImportError(
                    "httpx package not installed. Install with: pip install httpx"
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
        """Generate a completion using Ollama API."""
        client = self._get_client()
        
        # Convert messages to Ollama format
        ollama_messages = [
            {"role": m.role, "content": m.content}
            for m in messages
        ]
        
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": ollama_messages,
            "stream": False,
            "options": {
                "temperature": temperature,
            },
        }
        
        if max_tokens:
            payload["options"]["num_predict"] = max_tokens
        
        if json_mode:
            payload["format"] = "json"
        
        logger.debug(
            "ollama_request",
            model=self._model,
            messages_count=len(messages),
            temperature=temperature,
        )
        
        response = await client.post("/api/chat", json=payload)
        response.raise_for_status()
        
        data = response.json()
        
        return LLMResponse(
            content=data.get("message", {}).get("content", ""),
            model=data.get("model", self._model),
            usage={
                "prompt_tokens": data.get("prompt_eval_count", 0),
                "completion_tokens": data.get("eval_count", 0),
                "total_tokens": data.get("prompt_eval_count", 0) + data.get("eval_count", 0),
            },
            finish_reason=data.get("done_reason"),
            raw_response=data,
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
                    "ollama_retry",
                    attempt=attempt + 1,
                    max_retries=max_retries,
                    error=str(e),
                )
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
        
        raise last_error or Exception("Unknown error during Ollama completion")
    
    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None
