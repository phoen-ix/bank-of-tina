FROM python:3.15.2-slim-trixie

# Set working directory
WORKDIR /app

# Install system dependencies (mariadb-client for mariadb-dump/mariadb in backup/restore)
RUN apt-get update && apt-get install -y --no-install-recommends mariadb-client curl && rm -rf /var/lib/apt/lists/*

# Install dependencies (changes infrequently)
COPY requirements.lock .
RUN pip install --require-hashes --no-deps --no-cache-dir -r requirements.lock

# Copy application code (changes frequently — last). It stays owned by root so
# the running app can't modify itself; bytecode is compiled here for the same reason.
# The app writes only to these three (bind mounts, which must belong to uid 1000 on the host).
COPY app/ .
RUN python -m compileall -q . \
 && mkdir -p /uploads /backups /app/static/icons \
 && chown 1000:1000 /uploads /backups /app/static/icons

# Expose port
EXPOSE 5000

# Set environment variables
ENV FLASK_APP=app.py
ENV PYTHONUNBUFFERED=1

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD curl -f http://localhost:5000/health || exit 1

USER 1000:1000

# Run with gunicorn for production. One process (APScheduler must exist once);
# threads keep the app responsive while a backup or email run is in progress.
# No control socket: nothing uses gunicornc, and uid 1000 has no writable $HOME.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--timeout", "300", "--no-control-socket", "app:app"]
