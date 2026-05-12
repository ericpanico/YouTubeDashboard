.PHONY: setup run web once test status clean

PYTHON := venv/bin/python

setup:
	./scripts/setup.sh

run:
	./scripts/run.sh

web:
	$(PYTHON) -m src.app web --host 127.0.0.1 --port 5000

once:
	./scripts/check-config.sh
	$(PYTHON) -m src.app run-once

test:
	$(PYTHON) -m pytest src/tests/

status:
	$(PYTHON) -m src.cli status

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type f -name '*.pyc' -delete
	rm -rf .pytest_cache
