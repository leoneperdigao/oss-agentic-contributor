.PHONY: help install dev lint format typecheck test clean all

# Default target
help:
	@echo "OSS Orchestrator - Development Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make install     Install the package"
	@echo "  make dev         Install with dev dependencies"
	@echo ""
	@echo "Development:"
	@echo "  make lint        Run linter (ruff check)"
	@echo "  make format      Format code (ruff format)"
	@echo "  make typecheck   Run type checker (mypy)"
	@echo "  make test        Run tests (pytest)"
	@echo "  make all         Run format, lint, typecheck, and test"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean       Remove build artifacts"

# Installation
install:
	uv pip install -e .

dev:
	uv pip install -e ".[dev]"

# Development tasks
lint:
	uv run ruff check src/ tests/

format:
	uv run ruff format src/ tests/

typecheck:
	uv run mypy src/

test:
	uv run pytest tests/ -v

# Run all checks
all: format lint typecheck test

# Cleanup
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
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
