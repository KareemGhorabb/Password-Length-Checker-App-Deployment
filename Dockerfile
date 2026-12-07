FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_ENV=production \
    FLASK_DEBUG=false \
    APP_HOST=0.0.0.0 \
    APP_PORT=5000

WORKDIR /app

# Install Python dependencies first for better layer caching
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Copy only the application directories (never bake local .env into the image)
COPY backend/ ./backend/
COPY frontend/ ./frontend/

# Clean any host __pycache__ directories and switch to a non-root user
RUN find /app/backend -type d -name "__pycache__" -prune -exec rm -rf {} + && \
    useradd --create-home --shell /bin/bash appuser && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('APP_PORT', '5000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/api/live', timeout=3)" || exit 1

CMD ["python", "backend/app.py"]
