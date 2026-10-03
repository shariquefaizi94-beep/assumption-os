"""Assumption discovery agent.

Uses LLM to discover implicit assumptions from evidence.
Core principle: AI may propose, evidence must prove.
"""

import json
from typing import Any
from uuid import UUID

import structlog

from src.agents.prompts import (
    DISCOVERY_PROMPT,
    INVARIANT_GENERATION_PROMPT,
    SYSTEM_PROMPT,
)
from src.domain.models import (
    Assumption,
    AssumptionCategory,
    AssumptionStatus,
    Evidence,
    EvidenceType,
    Invariant,
    InvariantStatus,
    VerificationStrategy,
)
from src.graph.knowledge_graph import KnowledgeGraph
from src.llm.base import LLMMessage, LLMProvider

logger = structlog.get_logger()


class AssumptionDiscoveryAgent:
    """Agent that discovers assumptions from repository evidence.
    
    This agent:
    1. Gathers evidence from the knowledge graph
    2. Uses LLM to propose assumptions based on evidence
    3. Links assumptions to supporting evidence
    4. NEVER marks assumptions as verified (that's for the verification engine)
    """
    
    def __init__(self, llm: LLMProvider, knowledge_graph: KnowledgeGraph) -> None:
        self.llm = llm
        self.kg = knowledge_graph
        self._total_tokens = 0
    
    @property
    def total_tokens_used(self) -> int:
        """Total tokens used across all LLM calls."""
        return self._total_tokens
    
    async def discover_assumptions(
        self,
        context: str = "",
        max_assumptions: int = 20,
        temperature: float = 0.7,
    ) -> list[Assumption]:
        """Discover assumptions from evidence in the knowledge graph.
        
        Args:
            context: Additional context about the repository
            max_assumptions: Maximum number of assumptions to generate
            temperature: LLM temperature (higher = more creative)
            
        Returns:
            List of proposed assumptions (status=PROPOSED)
        """
        logger.info(
            "discovering_assumptions",
            evidence_count=len(self.kg.evidence_store),
            context_provided=bool(context),
        )
        
        # Gather evidence by category
        evidence_by_category = self._categorize_evidence()
        
        # Build prompt with evidence
        prompt = self._build_discovery_prompt(context, evidence_by_category)
        
        # Call LLM
        messages = [
            LLMMessage(role="system", content=SYSTEM_PROMPT),
            LLMMessage(role="user", content=prompt),
        ]
        
        response = await self.llm.complete_with_retry(
            messages,
            temperature=temperature,
            json_mode=True,
        )
        
        self._total_tokens += response.usage.get("total_tokens", 0)
        
        # Parse response
        assumptions = self._parse_assumptions(response.content, evidence_by_category)
        
        # Limit to max_assumptions
        assumptions = assumptions[:max_assumptions]
        
        # Add to knowledge graph
        for assumption in assumptions:
            self.kg.add_assumption(assumption)
        
        logger.info(
            "assumptions_discovered",
            count=len(assumptions),
            tokens_used=response.usage.get("total_tokens", 0),
        )
        
        return assumptions
    
    async def generate_invariant(
        self,
        assumption_id: str,
        temperature: float = 0.5,
    ) -> Invariant | None:
        """Generate a testable invariant for an assumption.
        
        Args:
            assumption_id: ID of the assumption
            temperature: LLM temperature (lower = more precise)
            
        Returns:
            Generated invariant or None if generation failed
        """
        assumption = self.kg.get_assumption(assumption_id)
        if not assumption:
            logger.warning("assumption_not_found", assumption_id=assumption_id)
            return None
        
        # Get supporting evidence
        evidence = self.kg.get_evidence_for_assumption(assumption_id)
        evidence_text = self._format_evidence_for_prompt(evidence)
        
        # Build prompt
        prompt = INVARIANT_GENERATION_PROMPT.format(
            assumption_id=assumption.id,
            title=assumption.title,
            statement=assumption.statement,
            category=assumption.category.value,
            evidence=evidence_text,
            verification_strategy=assumption.verification_strategy.value,
        )
        
        messages = [
            LLMMessage(role="system", content=SYSTEM_PROMPT),
            LLMMessage(role="user", content=prompt),
        ]
        
        response = await self.llm.complete_with_retry(
            messages,
            temperature=temperature,
            json_mode=True,
        )
        
        self._total_tokens += response.usage.get("total_tokens", 0)
        
        # Parse response
        invariant = self._parse_invariant(response.content, assumption)
        
        if invariant:
            self.kg.add_invariant(invariant)
            logger.info(
                "invariant_generated",
                invariant_id=invariant.id,
                assumption_id=assumption_id,
            )
        
        return invariant
    
    async def generate_all_invariants(
        self,
        temperature: float = 0.5,
    ) -> list[Invariant]:
        """Generate invariants for all assumptions without one.
        
        Returns:
            List of generated invariants
        """
        invariants = []
        
        for assumption in self.kg.assumptions.values():
            if not assumption.invariant_id:
                invariant = await self.generate_invariant(
                    assumption.id,
                    temperature=temperature,
                )
                if invariant:
                    invariants.append(invariant)
        
        return invariants
    
    def _categorize_evidence(self) -> dict[str, list[Evidence]]:
        """Categorize evidence by type for prompt building."""
        categories: dict[str, list[Evidence]] = {
            "kafka": [],
            "database": [],
            "transaction": [],
            "config": [],
            "other": [],
        }
        
        for evidence in self.kg.evidence_store.all():
            if evidence.evidence_type in (EvidenceType.KAFKA_CONFIG,):
                categories["kafka"].append(evidence)
            elif evidence.evidence_type in (
                EvidenceType.SQL_CONSTRAINT,
                EvidenceType.SQL_INDEX,
            ):
                categories["database"].append(evidence)
            elif evidence.evidence_type == EvidenceType.TRANSACTION_BOUNDARY:
                categories["transaction"].append(evidence)
            elif evidence.evidence_type in (
                EvidenceType.CONFIG_VALUE,
                EvidenceType.RETRY_CONFIG,
                EvidenceType.TIMEOUT_CONFIG,
            ):
                categories["config"].append(evidence)
            else:
                categories["other"].append(evidence)
        
        return categories
    
    def _build_discovery_prompt(
        self,
        context: str,
        evidence_by_category: dict[str, list[Evidence]],
    ) -> str:
        """Build the discovery prompt with evidence."""
        return DISCOVERY_PROMPT.format(
            context=context or "No additional context provided.",
            kafka_evidence=self._format_evidence_for_prompt(evidence_by_category["kafka"]),
            db_evidence=self._format_evidence_for_prompt(evidence_by_category["database"]),
            transaction_evidence=self._format_evidence_for_prompt(evidence_by_category["transaction"]),
            config_evidence=self._format_evidence_for_prompt(evidence_by_category["config"]),
            other_evidence=self._format_evidence_for_prompt(evidence_by_category["other"]),
        )
    
    def _format_evidence_for_prompt(self, evidence_list: list[Evidence]) -> str:
        """Format evidence list for inclusion in prompt."""
        if not evidence_list:
            return "No evidence in this category."
        
        lines = []
        for e in evidence_list[:30]:  # Limit to avoid token overflow
            lines.append(f"- [{e.evidence_type.value}] {e.description}")
            lines.append(f"  Location: {e.location}")
            if e.parsed_data:
                # Include key parsed data
                relevant_keys = ["constraint_type", "columns", "topic", "group_id", 
                                "class_name", "method_name", "propagation", "isolation"]
                data_parts = []
                for key in relevant_keys:
                    if key in e.parsed_data and e.parsed_data[key]:
                        data_parts.append(f"{key}={e.parsed_data[key]}")
                if data_parts:
                    lines.append(f"  Data: {', '.join(data_parts)}")
            lines.append("")
        
        return "\n".join(lines)
    
    def _parse_assumptions(
        self,
        llm_response: str,
        evidence_by_category: dict[str, list[Evidence]],
    ) -> list[Assumption]:
        """Parse LLM response into Assumption objects."""
        try:
            data = json.loads(llm_response)
        except json.JSONDecodeError as e:
            logger.error("json_parse_error", error=str(e), response=llm_response[:500])
            return []
        
        assumptions = []
        all_evidence = []
        for evidence_list in evidence_by_category.values():
            all_evidence.extend(evidence_list)
        
        for item in data.get("assumptions", []):
            try:
                # Map category
                category_str = item.get("category", "").lower().replace("-", "_")
                try:
                    category = AssumptionCategory(category_str)
                except ValueError:
                    category = AssumptionCategory.RELIABILITY
                
                # Map verification strategy
                strategy_str = item.get("verification_strategy", "runtime_test")
                try:
                    strategy = VerificationStrategy(strategy_str)
                except ValueError:
                    strategy = VerificationStrategy.RUNTIME_TEST
                
                # Find supporting evidence IDs
                evidence_ids = self._find_supporting_evidence(
                    item.get("evidence", []),
                    all_evidence,
                )
                
                # Get related component IDs
                component_ids = self._find_related_components(evidence_ids)
                
                assumption = Assumption(
                    id="",  # Will be generated by knowledge graph
                    title=item.get("title", "Untitled Assumption")[:200],
                    category=category,
                    statement=item.get("statement", ""),
                    rationale=f"Evidence: {', '.join(item.get('evidence', [])[:3])}",
                    risk_if_violated=item.get("risk_if_violated", "Unknown risk"),
                    verification_strategy=strategy,
                    status=AssumptionStatus.PROPOSED,  # Always PROPOSED - never verified by AI
                    evidence_ids=evidence_ids,
                    component_ids=component_ids,
                    confidence=min(max(float(item.get("confidence", 0.5)), 0.0), 1.0),
                )
                
                assumptions.append(assumption)
                
            except Exception as e:
                logger.warning("assumption_parse_error", error=str(e), item=item)
                continue
        
        return assumptions
    
    def _find_supporting_evidence(
        self,
        evidence_descriptions: list[str],
        all_evidence: list[Evidence],
    ) -> list[UUID]:
        """Find evidence IDs that match the descriptions."""
        matched_ids = []
        
        for evidence in all_evidence:
            for desc in evidence_descriptions:
                # Simple fuzzy match
                desc_lower = desc.lower()
                if (
                    desc_lower in evidence.description.lower()
                    or evidence.description.lower() in desc_lower
                    or (evidence.location.symbol and evidence.location.symbol.lower() in desc_lower)
                ):
                    matched_ids.append(evidence.id)
                    break
        
        return matched_ids[:10]  # Limit to prevent too many links
    
    def _find_related_components(self, evidence_ids: list[UUID]) -> list[UUID]:
        """Find components related to the given evidence."""
        component_ids: set[UUID] = set()
        
        for evidence_id in evidence_ids:
            evidence = self.kg.evidence_store.get(evidence_id)
            if not evidence:
                continue
            
            # Find components in the same file
            components = self.kg.evidence_graph.get_components_affected_by_file(
                evidence.location.file
            )
            for comp in components:
                if "component_id" in comp:
                    try:
                        component_ids.add(UUID(comp["component_id"]))
                    except ValueError:
                        pass
        
        return list(component_ids)[:5]
    
    def _parse_invariant(
        self,
        llm_response: str,
        assumption: Assumption,
    ) -> Invariant | None:
        """Parse LLM response into an Invariant object."""
        try:
            data = json.loads(llm_response)
        except json.JSONDecodeError as e:
            logger.error("json_parse_error", error=str(e), response=llm_response[:500])
            return None
        
        inv_data = data.get("invariant", {})
        if not inv_data:
            return None
        
        # Map verification strategy
        strategy_str = inv_data.get("verification_strategy", assumption.verification_strategy.value)
        try:
            strategy = VerificationStrategy(strategy_str)
        except ValueError:
            strategy = assumption.verification_strategy
        
        return Invariant(
            id="",  # Will be generated by knowledge graph
            title=inv_data.get("title", assumption.title)[:200],
            assumption_id=assumption.id,
            given=inv_data.get("given", ""),
            when=inv_data.get("when", ""),
            then=inv_data.get("then", ""),
            verification_strategy=strategy,
            status=InvariantStatus.UNKNOWN,  # Never verified by AI
            evidence_ids=assumption.evidence_ids.copy(),
            test_code=None,  # Will be generated by test generator
            static_rule=inv_data.get("static_check"),
        )
