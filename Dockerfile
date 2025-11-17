FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Optional: build tools to ensure wheels like httptools/uvloop can compile if needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
  && rm -rf /var/lib/apt/lists/*

# Install runtime dependencies
RUN pip install --upgrade pip && \
    pip install \
      "fastapi>=0.121.1" \
      "uvicorn[standard]>=0.38.0" \
      "pydantic>=2.12.4" \
      "python-dotenv>=1.2.1" \
      requests

# Copy application code
COPY . /app

# Use a non-root user
RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

