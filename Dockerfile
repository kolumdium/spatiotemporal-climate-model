# Magdeburg shadow / CoolWalks API image.
# Build:  docker build -t spatiotemporal-climate-model .
# Run:    docker run --rm -p 8000:8000 spatiotemporal-climate-model
# Docs:   http://localhost:8000/docs

FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS builder

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.13-slim-bookworm AS runtime

RUN apt-get update \
    && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Preprocessed Magdeburg footprints (FlatGeobuf). Override at runtime with a volume
# on /data if needed.
COPY data/buildings_geometry.fgb data/trees_geometry.fgb /data/
# Fixture city for network=fixture routing demos inside the container.
COPY tests/fixtures/city /app/tests/fixtures/city

ENV SCM_DATA_DIR=/data \
    SCM_FIXTURE_CITY=/app/tests/fixtures/city \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

COPY --from=builder /app/.venv /app/.venv

EXPOSE 8000
CMD ["uvicorn", "spatiotemporal_climate_model.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
