FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY tests/ ./tests/
COPY pyproject.toml .

# Generate bundled sample data at build time or runtime cleanly; run tests + full simulation
CMD ["sh", "-c", "pytest -q && python -m src.cli"]
