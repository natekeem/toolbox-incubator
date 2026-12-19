# Tool Box Backend (FastAPI + Gunicorn/UvicornWorker) — Target ToolBox Parity
FROM python:3.11-slim

ENV TOOLBOX_ENV=production \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    TOOLBOX_SQLITE_PATH=/data/toolbox.sqlite

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY . /app

RUN groupadd --system appgroup \
    && useradd --system --gid appgroup --home /app appuser \
    && mkdir -p /data \
    && chown -R appuser:appgroup /app /data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1

# Keep the Image admission queue, job state and per-user limits in one process.
CMD ["gunicorn", "app:app", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000", "--workers", "1", "--graceful-timeout", "30"]
