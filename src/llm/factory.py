"""LLM provider factory."""

import os

from src.llm.base import LLMProvider
from src.llm.providers.anthropic import AnthropicProvider
from src.llm.providers.ollama import OllamaProvider
from src.llm.providers.openai import OpenAIProvider


def create_llm_provider(
    provider: str = "openai",
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> LLMProvider:
    """Create an LLM provider instance.
    
    Args:
        provider: Provider name ("openai", "anthropic", "ollama")
        model: Model identifier (uses provider default if not specified)
        api_key: API key (reads from environment if not specified)
        base_url: Base URL for API (provider-specific defaults)
        
    Returns:
        LLMProvider instance
        
    Raises:
        ValueError: If provider is unknown
    """
    provider = provider.lower()
    
    if provider == "openai":
        key = api_key or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ValueError("OpenAI API key required. Set OPENAI_API_KEY or pass api_key.")
        return OpenAIProvider(
            api_key=key,
            model=model or "gpt-4o",
            base_url=base_url,
        )
    
    elif provider == "anthropic":
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise ValueError("Anthropic API key required. Set ANTHROPIC_API_KEY or pass api_key.")
        return AnthropicProvider(
            api_key=key,
            model=model or "claude-sonnet-4-20250514",
        )
    
    elif provider == "ollama":
        return OllamaProvider(
            model=model or "llama3.1",
            base_url=base_url or "http://localhost:11434",
        )
    
    else:
        raise ValueError(
            f"Unknown provider: {provider}. "
            f"Supported providers: openai, anthropic, ollama"
        )
