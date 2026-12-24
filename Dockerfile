# Vermicelli for linux/amd64 and linux/arm64. Every dependency has a prebuilt wheel, so no compiler is needed.
# 3.14 is the newest 3.14.x, so every release picks up the current Python and Debian security fixes.
ARG PYTHON_VERSION=3.14
FROM python:${PYTHON_VERSION}-slim

ARG VERSION=dev
LABEL org.opencontainers.image.title="Vermicelli" \
      org.opencontainers.image.description="The release control room for teams that ship many applications" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.url="https://namig7.github.io/vermicelli/" \
      org.opencontainers.image.source="https://github.com/namig7/vermicelli" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_RELOAD=0 \
    PORT=8000

WORKDIR /app

# The requirements first, so Docker reuses this layer while they do not change.
# The running app does not need pip, so it does not stay in the image.
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt \
    && pip uninstall -y --root-user-action=ignore pip

COPY . .

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/login', timeout=4)"]

# Apply database migrations once, then serve. One process with threads by default;
# WEB_CONCURRENCY=2 starts more processes (set SECRET_KEY then, so they share it).
CMD ["sh", "-c", "python scripts/init_db.py && exec gunicorn --bind 0.0.0.0:${PORT} --threads ${WEB_THREADS:-8} --worker-tmp-dir /dev/shm main:app"]
