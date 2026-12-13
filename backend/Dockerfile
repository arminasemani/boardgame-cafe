# ---- Builder: compile/install Python dependencies into an isolated venv ----
FROM python:3.11-slim AS builder

WORKDIR /app

# Build tooling only lives in this stage; the runtime image stays slim. Most
# dependencies ship wheels, but a few may still need headers to build.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        libffi-dev \
        libssl-dev \
        pkg-config \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=100 -r requirements.txt


# ---- Runtime: slim image with only the venv and app code ----
FROM python:3.11-slim AS runtime

WORKDIR /app

# libpq is the only system library needed at runtime (psycopg2-binary links it).
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY . .

EXPOSE 8000

# Migrations run only when the database is behind (see scripts/ensure_migrations.py).
CMD ["sh", "entrypoint.sh"]
