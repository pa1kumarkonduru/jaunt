FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv

# Set working directory
WORKDIR /app

# Enable bytecode compilation and unbuffered logging
ENV UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/app/.venv/bin:$PATH"

# Install project dependencies using uv frozen lock
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Copy application source code and pre-cached OSM data
COPY README.md /app/README.md
COPY src/ /app/src/
COPY data/raw/ /app/data/raw/
COPY data/scenarios.json /app/data/scenarios.json

# Install the application package
RUN uv sync --frozen --no-dev && useradd --create-home --uid 10001 jaunt && chown -R jaunt:jaunt /app
USER jaunt

# Expose HTTP API & Web UI port
EXPOSE 8000

# Healthcheck endpoint
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)"]

# Start FastAPI ASGI server with Uvicorn
CMD ["uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
