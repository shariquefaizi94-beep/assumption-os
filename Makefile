.PHONY: help install dev-install lint type-check test test-unit test-integration test-cov \
        format clean docker-build docker-up docker-down demo analyze evaluate \
        migrate db-upgrade db-downgrade

# Default target
help:
	@echo "AssumptionOS - AI-Powered Software Assumption Discovery"
	@echo ""
	@echo "Usage: make <target>"
	@echo ""
	@echo "Setup:"
	@echo "  install          Install production dependencies"
	@echo "  dev-install      Install development dependencies"
	@echo ""
	@echo "Development:"
	@echo "  lint             Run linter (ruff)"
	@echo "  type-check       Run type checker (mypy)"
	@echo "  format           Format code (ruff format)"
	@echo "  test             Run all tests"
	@echo "  test-unit        Run unit tests only"
	@echo "  test-integration Run integration tests only"
	@echo "  test-cov         Run tests with coverage"
	@echo ""
	@echo "Docker:"
	@echo "  docker-build     Build Docker images"
	@echo "  docker-up        Start all services"
	@echo "  docker-down      Stop all services"
	@echo ""
	@echo "Database:"
	@echo "  migrate          Create new migration"
	@echo "  db-upgrade       Apply all migrations"
	@echo "  db-downgrade     Rollback last migration"
	@echo ""
	@echo "Demo:"
	@echo "  demo             Run full demo analysis"
	@echo "  analyze          Analyze sample repository"
	@echo "  evaluate         Run evaluation suite"
	@echo ""
	@echo "Cleanup:"
	@echo "  clean            Remove build artifacts"

# =============================================================================
# Setup
# =============================================================================
install:
	pip install -e .

dev-install:
	pip install -e ".[dev]"
	pre-commit install

# =============================================================================
# Code Quality
# =============================================================================
lint:
	ruff check src apps tests

type-check:
	mypy src apps

format:
	ruff format src apps tests
	ruff check --fix src apps tests

# =============================================================================
# Testing
# =============================================================================
test:
	pytest tests/ -v

test-unit:
	pytest tests/unit/ -v

test-integration:
	pytest tests/integration/ -v

test-cov:
	pytest tests/ --cov=src --cov=apps --cov-report=term-missing --cov-report=html

# =============================================================================
# Docker
# =============================================================================
docker-build:
	docker-compose build

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

docker-logs:
	docker-compose logs -f

# =============================================================================
# Database
# =============================================================================
migrate:
	@read -p "Migration message: " msg; \
	alembic revision --autogenerate -m "$$msg"

db-upgrade:
	alembic upgrade head

db-downgrade:
	alembic downgrade -1

# =============================================================================
# Demo & Analysis
# =============================================================================
demo:
	@echo "=========================================="
	@echo "AssumptionOS Demo"
	@echo "=========================================="
	@echo ""
	@echo "Starting infrastructure..."
	docker-compose up -d postgres redis
	@sleep 5
	@echo ""
	@echo "Running database migrations..."
	alembic upgrade head
	@echo ""
	@echo "Analyzing sample system..."
	python -m src.cli analyze examples/sample-system --output demo-report.md
	@echo ""
	@echo "=========================================="
	@echo "Demo complete! See demo-report.md"
	@echo "=========================================="

analyze:
	@if [ -z "$(REPO)" ]; then \
		echo "Usage: make analyze REPO=path/to/repo"; \
		exit 1; \
	fi
	python -m src.cli analyze $(REPO)

evaluate:
	@echo "Running evaluation suite..."
	python -m evaluation.runners.run_evaluation
	@echo "Results saved to evaluation/reports/"

# =============================================================================
# Development Server
# =============================================================================
run:
	uvicorn apps.api.main:app --reload --host 0.0.0.0 --port 8000

run-worker:
	celery -A apps.worker.celery_app worker --loglevel=info

# =============================================================================
# Cleanup
# =============================================================================
clean:
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info/
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/
	rm -rf .ruff_cache/
	rm -rf htmlcov/
	rm -rf .coverage
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
