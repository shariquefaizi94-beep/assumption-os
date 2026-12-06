# AssumptionOS API
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git curl \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --shell /bin/bash appuser
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY apps/ ./apps/
RUN pip install --no-cache-dir . && chown -R appuser:appuser /app
USER appuser
ENV PYTHONUNBUFFERED=1
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1
EXPOSE 8000
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
