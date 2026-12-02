# Collector / scheduler image (Member 3). Runs src/processing/scheduler.py:
# collect forecasts (Member 1) -> load forecast revisions -> store THI, every
# COLLECTION_INTERVAL_MINUTES. See docs/etl_processing.md and docker-compose.yml.
FROM python:3.12-slim

# Logs straight to `docker compose logs`; no .pyc files in the image.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so code changes do not reinstall them.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Only the code the pipeline runs. Data lives in the mounted volume /app/data.
COPY src/ src/

# Run as a normal user, not root.
RUN useradd --create-home --uid 10001 collector \
    && mkdir -p /app/data \
    && chown collector /app/data
USER collector

# SIGTERM from `docker stop` lets the current step finish (scheduler.py handles it).
STOPSIGNAL SIGTERM
CMD ["python", "-m", "src.processing.scheduler"]
