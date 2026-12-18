# syntax=docker/dockerfile:1
FROM python:3.12-slim AS runtime
ARG APP_VERSION=latest
LABEL org.opencontainers.image.title="StackBridge" \
      org.opencontainers.image.description="Self-hosted document importer for BookStack" \
      org.opencontainers.image.version="${APP_VERSION}"
ENV STACKBRIDGE_VERSION="${APP_VERSION}" \
    AI_MAX_INPUT_TOKENS=3000 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN sed '/^Flask/d' requirements.txt > /tmp/stackbridge-runtime.txt \
    && pip install --no-cache-dir -r /tmp/stackbridge-runtime.txt \
    && rm /tmp/stackbridge-runtime.txt
COPY VERSION config.py manage.py version.py ./
COPY services ./services
COPY stackbridge ./stackbridge
COPY --exclude=tests.py --exclude=test_*.py --exclude=advanced_views.py --exclude=module_views.py --exclude=module_forms.py --exclude=rag.py --exclude=collaboration.py workspace ./workspace
COPY --exclude=stackcollab-live.js --exclude=admin.js --exclude=app.js static ./static
COPY templates/django ./templates/django
COPY scripts/setup_env.py ./scripts/
COPY scripts/docker-entrypoint.sh /usr/local/bin/stackbridge-entrypoint
RUN chmod +x /usr/local/bin/stackbridge-entrypoint
EXPOSE 5050
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:5050/api/health', timeout=3)"]
ENTRYPOINT ["/usr/local/bin/stackbridge-entrypoint"]
CMD ["python", "-m", "stackbridge.server"]

FROM runtime AS development
COPY stackbridge_addons ./stackbridge_addons
COPY workspace ./workspace
COPY static ./static

FROM runtime AS core
