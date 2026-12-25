FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/Fireguy1/repo-intelligence-agent"

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 REPO_AGENT_DATA_DIR=/data
WORKDIR /app
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt \
    && useradd --system --create-home appuser \
    && mkdir -p /data /home/appuser/.cache \
    && chown appuser:appuser /data /home/appuser/.cache
COPY backend/*.py backend/
COPY backend/static/*.js backend/static/*.css backend/static/*.html backend/static/
COPY repo_agent/*.py repo_agent/
COPY examples/labels.py examples/
USER appuser
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
