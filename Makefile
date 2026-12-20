.PHONY: install test lint eval serve
install:
	pip install -e ".[dev]"
test:
	pytest -q
lint:
	ruff check . && ruff format --check .
eval:
	expense-audit eval
serve:
	expense-audit serve
