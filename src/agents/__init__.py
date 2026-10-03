"""Agent module for AI-powered assumption discovery.

Agents use LLMs to discover and reason about assumptions, but
NEVER verify assumptions - that's the job of the verification engine.

Core principle: AI may propose, evidence must prove.
"""

from .discovery import AssumptionDiscoveryAgent

__all__ = ["AssumptionDiscoveryAgent"]
