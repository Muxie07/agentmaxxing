.PHONY: test lint demo live study

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

demo:
	uv run python scripts/demo.py

live:
	uv run python scripts/live_demo.py

study:
	@echo "make study is built in M4; not implemented yet." && exit 1
