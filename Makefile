.PHONY: install lint format test cov bench report check security demo serve clean

install:
	pip install -e ".[dev,serve]"

lint:
	ruff check .
	ruff format --check .

format:
	ruff format .
	ruff check --fix .

test:
	pytest

cov:
	pytest --cov --cov-report=term-missing

bench:
	icp bench
	icp report

report:
	icp report --check

security:
	bandit -q -c pyproject.toml -r src
	pip-audit

check: lint cov report
	icp rules validate
	icp bench --check

demo:
	icp demo

serve:
	icp serve

clean:
	rm -rf .pytest_cache .ruff_cache .coverage htmlcov build dist src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
