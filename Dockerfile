# Tender Sync - Docker Image for Google Cloud Run
#
# Build:
#   docker build -t tender-sync .
#
# Run locally:
#   docker run -p 8080:8080 --env-file .env tender-sync
#
# Deploy to Cloud Run:
#   gcloud run deploy tender-sync --source . --region asia-south1

FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first (for better caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY tender_sync/ tender_sync/
COPY scripts/ scripts/

# Create a non-root user for security
RUN useradd --create-home --shell /bin/bash appuser
USER appuser

# Environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Expose port
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8080/health', timeout=5)" || exit 1

# Run the API server with gunicorn
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 0 scripts.api_server:app
