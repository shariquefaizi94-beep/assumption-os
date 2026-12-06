# AssumptionOS

**AI-Powered Software Assumption Discovery and Verification**

[![Stars](https://img.shields.io/github/stars/shariquefaizi94-beep/assumption-os?style=social)](https://github.com/shariquefaizi94-beep/assumption-os/stargazers)
[![Release](https://img.shields.io/github/v/release/shariquefaizi94-beep/assumption-os?logo=github)](https://github.com/shariquefaizi94-beep/assumption-os/releases/latest)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-059669)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-159579)](docs/CONTRIBUTING.md)

> Core principle: **AI may propose, evidence must prove.**

AssumptionOS discovers implicit assumptions in your codebase—Kafka ordering, idempotency, transaction boundaries—and converts them into testable invariants that are verified deterministically.

> [!TIP]
> If AssumptionOS is useful or interesting to you, **[give it a ⭐](https://github.com/shariquefaizi94-beep/assumption-os/stargazers)** — it helps other engineers find it.

## 🎯 The Problem

Software systems are built on assumptions that are rarely documented:
- "Events for the same order arrive in order" (Kafka partitioning)
- "Payment processing is idempotent" (unique constraints)
- "This operation is atomic" (transaction boundaries)

When these assumptions are violated, bugs emerge. AssumptionOS makes these assumptions explicit and verifiable.

## ✨ Key Features

- **Evidence-Based Discovery**: Extract facts from code, config, SQL schemas, and git history
- **AI-Powered Analysis**: Use LLMs to propose assumptions based on evidence
- **Deterministic Verification**: Prove invariants through static analysis, schema inspection, and tests
- **PR Impact Analysis**: Understand which assumptions are affected by code changes
- **Zero Trust AI**: AI never marks assumptions as verified—only the verification engine can

## 🏗️ Architecture

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/architecture-dark.svg">
    <img src="assets/diagrams/architecture-light.svg" alt="AssumptionOS architecture: the target repository is scanned by ingestion, parsed for Java, SQL, config and git evidence and stored in an evidence graph; the AI discovery agent uses that evidence and an LLM provider to propose assumptions; the evidence validator rejects ungrounded claims; the invariant compiler turns grounded assumptions into checks; only the verification engine marks invariants verified or violated, feeding PR impact analysis and the API" width="740">
  </picture>
</p>

Evidence flows down, AI proposals cross over, and proof flows up: the AI agent can only **propose**; only the deterministic verification engine can mark an invariant **VERIFIED** or **VIOLATED**.

<sub>Diagram made with [Archify](https://github.com/tt-a1i/archify); every component is traced to the source lines that implement it in [`assets/diagrams/architecture.archify.json`](assets/diagrams/architecture.archify.json).</sub>

<details>
<summary>Text version</summary>

```
┌─────────────────────────────────────────────────────────────────┐
│                         AssumptionOS                            │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │  Ingestion  │→ │   Parsers   │→ │  Evidence   │             │
│  │  Service    │  │ Java/SQL/   │  │   Store     │             │
│  └─────────────┘  │   Config    │  └─────────────┘             │
│                   └─────────────┘         ↓                     │
│  ┌─────────────────────────────────────────────────────────────┤
│  │                   Knowledge Graph                           │
│  │  Components ←→ Evidence ←→ Assumptions ←→ Invariants        │
│  └─────────────────────────────────────────────────────────────┤
│         ↓                    ↓                    ↓             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │     AI      │  │  Evidence   │  │ Verification│             │
│  │  Discovery  │  │  Validator  │  │   Engine    │             │
│  │   Agent     │  │             │  │             │             │
│  └─────────────┘  └─────────────┘  └─────────────┘             │
│         ↓                                   ↓                   │
│  ┌─────────────┐                    ┌─────────────┐             │
│  │  Invariant  │                    │     PR      │             │
│  │  Compiler   │                    │   Impact    │             │
│  └─────────────┘                    └─────────────┘             │
└─────────────────────────────────────────────────────────────────┘
```

</details>

### The life of one assumption

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/assumption-lifecycle-dark.svg">
    <img src="assets/diagrams/assumption-lifecycle-light.svg" alt="Lifecycle of one assumption: the AI can only create it as Proposed; the evidence validator moves it to Evidence mapped, or to Rejected when evidence does not back it; the verification engine then moves it to Verified when the compiled check passes, or to Violated when it fails." width="820">
  </picture>
</p>

The AI can only ever create an assumption as **Proposed**. Weak evidence keeps it there, and an engine error leaves it unchanged; only a deterministic check can move it to Verified or Violated.

<sub>Made with [Archify](https://github.com/tt-a1i/archify); each step links to the code that implements it in [`assets/diagrams/assumption-lifecycle.archify.json`](assets/diagrams/assumption-lifecycle.archify.json).</sub>

## 🚀 Quick Start

Run the API from the published container (then open http://localhost:8000/docs):

```bash
docker run --rm -p 8000:8000 ghcr.io/shariquefaizi94-beep/assumption-os
```

### Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/assumption-os.git
cd assumption-os

# Install dependencies
pip install -e ".[dev]"

# Or with poetry
poetry install
```

### Running the API

```bash
# Start with Docker
make docker-up

# Or run directly
uvicorn apps.api.main:app --reload
```

### Analyze a Repository

```bash
# Start analysis
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{"repository_path": "./examples/sample-system"}'

# Response: {"analysis_id": "...", "status": "pending", ...}

# Check status
curl http://localhost:8000/api/v1/analyze/{analysis_id}
```

### Discover Assumptions (requires LLM API key)

```bash
export OPENAI_API_KEY=your-key

curl -X POST http://localhost:8000/api/v1/assumptions/discover \
  -H "Content-Type: application/json" \
  -d '{"analysis_id": "...", "context": "Spring Boot payment system"}'
```

### Verify Invariants

```bash
curl -X POST http://localhost:8000/api/v1/verify \
  -H "Content-Type: application/json" \
  -d '{"analysis_id": "..."}'
```

## 📊 Assumption Categories

| Category | Description | Example |
|----------|-------------|---------|
| `idempotency` | Operations safe to retry | UNIQUE constraint prevents duplicates |
| `ordering` | Event/message ordering | Kafka partition key ensures order |
| `transactional_integrity` | Atomic operations | @Transactional boundary |
| `data_consistency` | Data constraints | Foreign key relationships |
| `concurrency` | Thread safety | @Version optimistic locking |
| `retry_safety` | Retry behavior | Retryable operations |
| `messaging` | Message delivery | At-least-once semantics |

## 🔍 Verification Strategies

- **Static Analysis**: Pattern matching, annotation checking
- **SQL Constraints**: Schema inspection for UNIQUE, FK, CHECK
- **Config Checks**: Validate configuration values
- **Runtime Tests**: Testcontainers-based verification
- **Architecture Checks**: Dependency and layer validation

## 📁 Project Structure

```
assumption-os/
├── apps/api/              # FastAPI REST service
├── src/
│   ├── agents/            # AI discovery agent
│   ├── architecture/      # Component extraction
│   ├── assumptions/       # Validation
│   ├── domain/            # Core models
│   ├── evidence/          # Evidence storage
│   ├── git_analysis/      # Git history analysis
│   ├── graph/             # Knowledge graph
│   ├── ingestion/         # Repository scanning
│   ├── invariants/        # Invariant compilation
│   ├── llm/               # LLM providers
│   ├── parsers/           # Java/SQL/Config parsing
│   ├── pr_analysis/       # PR impact analysis
│   └── verification/      # Verification engine
├── evaluation/            # Evaluation framework
├── examples/sample-system # Sample repository
├── tests/                 # Test suite
└── docs/                  # Documentation
```

## 🧪 Testing

```bash
# Run all tests
make test

# Run with coverage
make test-cov

# Run specific tests
pytest tests/test_evidence.py -v
```

## 📖 API Reference

See [API Documentation](http://localhost:8000/docs) when running the service.

### Key Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/analyze` | POST | Start repository analysis |
| `/api/v1/assumptions/discover` | POST | Discover assumptions via AI |
| `/api/v1/verify` | POST | Verify invariants |
| `/api/v1/pr/analyze` | POST | Analyze PR impact |

## 🔒 Core Principles

1. **Evidence-Based**: Every assumption must be grounded in code evidence
2. **AI Proposes, Engine Verifies**: AI can suggest, but only verification engine can confirm
3. **Deterministic Verification**: Proofs are repeatable and auditable
4. **Source Traceability**: All evidence links back to file:line

## 🤝 Contributing

Contributions are welcome! See [CONTRIBUTING.md](docs/CONTRIBUTING.md) for guidelines.

## 📄 License

MIT License - see [LICENSE](LICENSE)
