.PHONY: install test run serve docker-build docker-run

PYTHON := .venv/bin/python
PYTEST := .venv/bin/pytest

install:
	uv venv && uv pip install -r requirements.txt

test:
	$(PYTEST) -v

run:
	$(PYTEST) -q && $(PYTHON) -m src.cli --output output

HOST ?= 127.0.0.1

serve:
	$(PYTHON) -m uvicorn src.api.app:app --host $(HOST) --port 8000

docker-build:
	docker build -t yubi-portfolio-p5 .

docker-run:
	docker run --rm -e GEMINI_API_KEY=$${GEMINI_API_KEY:-} -v "$$(pwd)/output:/app/output" yubi-portfolio-p5
