# syntax=docker/dockerfile:1
FROM python:3.12-slim

# Same uv version as the root Dockerfile, for consistency.
COPY --from=ghcr.io/astral-sh/uv:0.12.17 /uv /uvx /bin/

WORKDIR /app
COPY main.py .

RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --system fastapi uvicorn

EXPOSE 9000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9000"]
