FROM python:3.11-slim

WORKDIR /app

# Install system build dependencies, libpq, libffi, and libssl
RUN apt-get update && apt-get install -y --no-install-recommends     build-essential     libpq-dev     libffi-dev     libssl-dev     pkg-config     && rm -rf /var/lib/apt/lists/*

# Use an isolated virtual environment (eliminates PEP 668 restrictions and supports multi-platform ARM64 / x86_64)
RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=100 -r requirements.txt

COPY . .

EXPOSE 8000

# Run migrations, seed demo data, and launch FastAPI server
CMD ["sh", "-c", "alembic upgrade head && python init_db.py && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
