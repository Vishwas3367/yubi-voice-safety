FROM python:3.12-slim AS base

WORKDIR /app
RUN pip install --no-cache-dir uv==0.5.14
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
COPY datasets ./datasets
RUN uv sync --frozen --no-dev
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["uvicorn", "voice_safety.main:app", "--host", "0.0.0.0", "--port", "8000"]
