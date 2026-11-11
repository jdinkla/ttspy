# ttspy justfile

default:
    @just --list

# Install dependencies
build:
    uv sync

# Run tests
test:
    uv run pytest tests/

# Run tests with coverage report
coverage:
    uv run pytest --cov=src/tts --cov-report=term --cov-report=html tests/

# Lint with ruff
lint:
    uv run ruff check src tests
