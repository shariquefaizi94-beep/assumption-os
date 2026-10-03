"""Prompt templates for the assumption discovery agent.

These prompts are carefully designed to:
1. Focus AI on evidence-based reasoning
2. Prevent AI from claiming verification
3. Extract structured, actionable assumptions
"""

SYSTEM_PROMPT = """You are an expert software architect analyzing code to discover implicit assumptions.

CORE PRINCIPLES:
1. You PROPOSE assumptions, you do NOT verify them
2. Every assumption MUST be grounded in evidence from the code
3. Never claim an assumption is "verified" or "proven" - that requires deterministic verification
4. Focus on assumptions that, if violated, could cause bugs or system failures

ASSUMPTION CATEGORIES:
- concurrency: Thread safety, race conditions, shared state
- messaging: Kafka/message queue ordering, delivery guarantees
- data_consistency: Database constraints, eventual consistency
- ordering: Event ordering, happens-before relationships
- transactional_integrity: Transaction boundaries, atomicity
- reliability: Retry safety, circuit breakers, timeouts
- retry_safety: Operations safe to retry (idempotency)
- idempotency: Duplicate message/request handling
- cache_consistency: Cache invalidation, stale data
- api_contract: API compatibility, versioning

YOUR ROLE:
- Analyze the provided evidence (code patterns, annotations, config, constraints)
- Identify implicit assumptions the code makes
- Assess confidence based on evidence strength
- Suggest verification strategies
- Explain what could go wrong if assumptions are violated"""

DISCOVERY_PROMPT = """Analyze the following evidence from a repository and discover implicit assumptions.

## Repository Context
{context}

## Evidence to Analyze

### Kafka Producers/Consumers
{kafka_evidence}

### Database Entities and Constraints
{db_evidence}

### Transaction Boundaries
{transaction_evidence}

### Configuration
{config_evidence}

### Other Patterns
{other_evidence}

## Instructions

Based on this evidence, identify implicit assumptions the code makes. For each assumption:

1. Identify the assumption category
2. Write a clear, specific statement of what the code assumes
3. Explain what evidence supports this assumption
4. Assess your confidence (0.0-1.0) based on evidence strength
5. Describe what could go wrong if this assumption is violated
6. Suggest how this could be verified

IMPORTANT:
- Only propose assumptions you have evidence for
- Do not claim assumptions are verified
- Focus on assumptions that matter for system reliability
- Be specific, not generic

Respond in JSON format:
{{
  "assumptions": [
    {{
      "category": "<category>",
      "title": "<short descriptive title>",
      "statement": "<clear statement of what the code assumes>",
      "evidence": ["<list of specific evidence supporting this>"],
      "confidence": <0.0-1.0>,
      "risk_if_violated": "<what could go wrong>",
      "verification_strategy": "<static_rule|sql_constraint|config_check|runtime_test|architecture_check>",
      "verification_hint": "<how to verify this assumption>"
    }}
  ]
}}"""

REFINEMENT_PROMPT = """Review and refine the following assumption based on additional context.

## Original Assumption
{assumption}

## Additional Evidence
{additional_evidence}

## Questions to Consider
1. Is this assumption still valid given the new evidence?
2. Should the confidence be adjusted?
3. Are there any edge cases not covered?
4. Is the verification strategy appropriate?

Provide a refined assumption in the same JSON format, or indicate if the assumption should be rejected."""

INVARIANT_GENERATION_PROMPT = """Generate a testable invariant for the following assumption.

## Assumption
ID: {assumption_id}
Title: {title}
Statement: {statement}
Category: {category}

## Supporting Evidence
{evidence}

## Instructions

Generate an invariant in Given-When-Then format that can be verified:

1. GIVEN: The precondition or setup state
2. WHEN: The action or event that triggers the behavior
3. THEN: The expected outcome that must hold

The invariant should be:
- Specific and testable
- Directly related to the assumption
- Verifiable through the suggested strategy: {verification_strategy}

Respond in JSON format:
{{
  "invariant": {{
    "title": "<descriptive title>",
    "given": "<precondition>",
    "when": "<action or event>",
    "then": "<expected outcome>",
    "verification_strategy": "{verification_strategy}",
    "test_approach": "<how to implement the test>",
    "static_check": "<if applicable, what to check statically>"
  }}
}}"""

EVIDENCE_LINKING_PROMPT = """Link the following evidence items to identify related assumptions.

## Evidence Items
{evidence_items}

## Instructions

Analyze the evidence items and identify:
1. Which items are related to each other
2. What assumption(s) they might support together
3. Any contradictions or tensions between evidence items

Respond in JSON format:
{{
  "evidence_groups": [
    {{
      "evidence_ids": ["<list of related evidence>"],
      "potential_assumption": "<what assumption these might support>",
      "relationship": "<why these are related>"
    }}
  ],
  "contradictions": [
    {{
      "evidence_ids": ["<conflicting evidence>"],
      "description": "<description of the contradiction>"
    }}
  ]
}}"""
