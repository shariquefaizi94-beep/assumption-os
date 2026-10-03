# ADR-002: Knowledge Graph Architecture

## Status
Accepted

## Context

AssumptionOS needs to track relationships between:
- Source code components (classes, methods, services)
- Evidence (facts extracted from code)
- Assumptions (AI-proposed hypotheses)
- Invariants (testable assertions)
- Verification results

We needed a data structure that supports:
- Efficient traversal of relationships
- Impact analysis (what assumptions are affected by file changes)
- Evidence linking (tracing assumptions back to source)

## Decision

Use a unified Knowledge Graph with NetworkX for in-memory graph operations.

### Structure

```
KnowledgeGraph
├── SystemArchitecture
│   ├── Components (nodes)
│   └── Relationships (edges)
├── EvidenceStore (indexed storage)
├── EvidenceGraph (NetworkX graph)
├── Assumptions (dict)
├── Invariants (dict)
└── VerificationResults (dict)
```

### Node Types
- `evidence` - Facts extracted from code
- `component` - Architecture components
- `assumption` - AI-proposed assumptions
- `invariant` - Testable assertions
- `file` - Source files
- `symbol` - Code symbols (classes, methods)

### Edge Types
- `FOUND_IN` - Evidence → File
- `REFERENCES` - Evidence → Symbol
- `SUPPORTS` - Evidence → Assumption
- `VERIFIES` - Evidence → Invariant
- `ASSUMPTION_FOR` - Assumption → Component
- Architecture relationships (PRODUCES, CONSUMES, etc.)

## Consequences

### Positive
- Efficient graph traversal for impact analysis
- Multiple indexes for fast lookups
- Clear relationship modeling
- Supports visualization

### Negative
- In-memory only (no persistence in this version)
- Memory usage scales with repository size
- NetworkX not ideal for very large graphs

### Future Considerations
- Add PostgreSQL persistence
- Consider Neo4j for larger deployments
- Add graph visualization UI
