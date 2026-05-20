# syntax=docker/dockerfile:1.7

# ---------- Stage 1: builder ----------
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# build-essential is needed to compile bcrypt if no wheel is available
# for the target arch (e.g. arm64). It is dropped in the runtime stage.
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY requirements.txt .

RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --upgrade pip \
 && /opt/venv/bin/pip install -r requirements.txt

# ---------- Stage 2: runtime ----------
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    LOG_LEVEL=INFO

# Non-root user with a fixed high UID — required for Pod Security Standards
# "restricted" and works with runAsNonRoot: true.
RUN groupadd --system --gid 10001 app \
 && useradd  --system --uid 10001 --gid app --home /app --shell /usr/sbin/nologin app

# Drop in the virtualenv built in stage 1.
COPY --from=builder /opt/venv /opt/venv

WORKDIR /app

# Copy application source. .dockerignore filters out cruft.
COPY --chown=app:app main.py /app/main.py
COPY --chown=app:app templates /app/templates
COPY --chown=app:app static /app/static
COPY --chown=app:app dictionary /app/dictionary

USER app

EXPOSE 8000

# Docker-level healthcheck. Kubernetes uses its own probes from k8s/*.yaml,
# but this is useful for `docker ps` and any non-k8s smoke testing.
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request,sys; \
    sys.exit(0) if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else sys.exit(1)" \
    || exit 1

# Single uvicorn worker per container — Kubernetes scales horizontally via HPA.
# --proxy-headers respects X-Forwarded-* if you front it with an ingress.
CMD ["uvicorn", "main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--proxy-headers", \
     "--no-access-log"]
