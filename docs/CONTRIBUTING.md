# Contributing to AssumptionOS

Thank you for your interest in contributing to AssumptionOS!

## Getting Started

1. Fork the repository
2. Clone your fork
3. Install development dependencies:
   ```bash
   pip install -e ".[dev]"
   ```

## Development Workflow

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src --cov-report=html

# Run specific tests
pytest tests/test_evidence.py -v
```

### Code Style

We use:
- `ruff` for linting and formatting
- `mypy` for type checking

```bash
# Format code
ruff format src tests

# Check linting
ruff check src tests

# Type check
mypy src
```

### Commit Messages

Follow conventional commits:
- `feat:` New feature
- `fix:` Bug fix
- `docs:` Documentation
- `test:` Tests
- `refactor:` Code refactoring

Example: `feat: add support for Kotlin parsing`

## Architecture Guidelines

### Core Principles

1. **AI May Propose, Evidence Must Prove**
   - Never have AI mark assumptions as verified
   - Always validate evidence exists

2. **Evidence Traceability**
   - All evidence must link to file:line
   - Assumptions must link to evidence

3. **Deterministic Verification**
   - Verification results must be reproducible
   - Use static analysis, schema checks, tests

### Adding a New Parser

1. Create parser in `src/parsers/<language>/`
2. Define models for parsed structures
3. Implement `parse(source_code, file_path)` method
4. Add to `ArchitectureExtractor` integration
5. Write tests

### Adding a New Verification Strategy

1. Add strategy to `VerificationStrategy` enum
2. Implement in `VerificationEngine._verify_<strategy>`
3. Update `InvariantCompiler` to generate artifacts
4. Write tests

## Pull Request Process

1. Create a feature branch
2. Make changes with tests
3. Ensure CI passes
4. Request review
5. Squash and merge

## Questions?

Open an issue or start a discussion!
