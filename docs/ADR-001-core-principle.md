# ADR-001: Core Principle - AI May Propose, Evidence Must Prove

## Status
Accepted

## Context

AssumptionOS uses AI (LLMs) to discover implicit assumptions in codebases. However, AI models can hallucinate—generating plausible-sounding but incorrect statements. In a system designed to discover and verify software assumptions, this is dangerous.

We needed to establish a clear boundary between what AI can do and what requires deterministic verification.

## Decision

**Core Principle: AI may propose, evidence must prove.**

### Implementation

1. **AI Discovery Agent**
   - Can analyze evidence and propose assumptions
   - Can generate invariants in Given-When-Then format
   - Can assess confidence levels
   - **Cannot** mark assumptions as verified
   - **Cannot** fabricate evidence

2. **Evidence Validator**
   - Validates that all linked evidence actually exists
   - Rejects assumptions with fabricated or missing evidence
   - Checks evidence type matches assumption category

3. **Verification Engine**
   - **Only** component that can mark invariants as VERIFIED or VIOLATED
   - Uses deterministic methods: static analysis, SQL inspection, tests
   - Results are auditable and reproducible

4. **Trust Hierarchy**
   ```
   Evidence (Facts from Code) > AI Proposals > Nothing
   ```

## Consequences

### Positive
- Users can trust verification results
- Clear separation of concerns
- Hallucinations are caught by validation
- Audit trail from evidence to verification

### Negative
- More complex architecture
- Slower than just trusting AI
- Some assumptions may be unverifiable

### Neutral
- Requires careful prompt engineering
- Evidence linking adds overhead

## Notes

This principle is enforced through:
- `AssumptionStatus.PROPOSED` as default (never VERIFIED from AI)
- `EvidenceValidator` rejecting assumptions without evidence
- `VerificationEngine` as sole authority on verification status
