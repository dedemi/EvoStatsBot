FROM restic/restic:0.20.0 AS restic

FROM python:3.11-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --system --uid 10001 --no-create-home --home-dir /tmp evostats

FROM runtime AS backup
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-15 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=restic /usr/bin/restic /usr/local/bin/restic
COPY backup_job.py .
USER 10001:10001
CMD ["python", "backup_job.py", "--schedule"]

FROM runtime AS bot
COPY api.py config.py database.py main.py metrics.py utils.py ./
COPY cogs ./cogs
USER 10001:10001
CMD ["python", "main.py"]
