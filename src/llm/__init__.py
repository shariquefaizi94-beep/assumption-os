"""LLM abstraction module.

Provides a unified interface for different LLM providers:
- OpenAI (GPT-4, GPT-4o)
- Anthropic (Claude)
- Ollama (local models)
"""

from .base import LLMProvider, LLMResponse
from .factory import create_llm_provider

__all__ = ["LLMProvider", "LLMResponse", "create_llm_provider"]
