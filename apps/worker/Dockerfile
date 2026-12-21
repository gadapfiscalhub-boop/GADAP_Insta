FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STUDIO_STORAGE_ROOT=/storage/studio

RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg \
      fonts-dejavu-core \
      ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt requirements-media.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-media.txt

RUN useradd --create-home --shell /usr/sbin/nologin worker \
    && mkdir -p /storage/studio \
    && chown -R worker:worker /storage /app

COPY --chown=worker:worker app ./app
COPY --chown=worker:worker scripts ./scripts

USER worker

HEALTHCHECK --interval=60s --timeout=15s --retries=3 \
  CMD ["python", "scripts/health_check.py", "--strict"]

CMD ["python", "-m", "app.main"]
