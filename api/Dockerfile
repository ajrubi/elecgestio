# Python version must match api/.python-version.
ARG PYTHON_VERSION=3.14.6

# --- Build: dependencies from uv.lock -------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS build
RUN pip install --no-cache-dir uv==0.12.13
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev

# --- Runtime: interpreter + venv + code, non-root ------------------------------
FROM python:${PYTHON_VERSION}-slim
# Security patches of the Debian base (Trivy gate): the published slim image can lag behind
# Debian security updates (e.g. perl-base CVE-2026-13221, fixed in 5.40.1-6+deb13u1).
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*
RUN groupadd --system app && useradd --system --gid app --no-create-home app
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=build /app/src /app/src
COPY alembic.ini ./
COPY migrations ./migrations
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 8000
# Single worker: login rate limiting and the public cache live in memory (single container).
CMD ["uvicorn", "elecgestio_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log", "--proxy-headers", "--forwarded-allow-ips", "*"]
