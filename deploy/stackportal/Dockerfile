FROM python:3.12-slim-bookworm AS portal
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    STACKPORTAL_DATA_DIR=/var/lib/stackportal STACKPORTAL_MODULE_DIR=/opt/stackportal/modules \
    STACKBRIDGE_DATA_DIR=/var/lib/stackportal REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
WORKDIR /app
COPY deploy/stackportal/requirements.txt /tmp/portal-requirements.txt
RUN pip install --no-cache-dir -r /tmp/portal-requirements.txt \
    && mkdir -p /app/logs /var/lib/stackportal /opt/stackportal/modules
COPY manage_portal.py ./
COPY stackportal ./stackportal
COPY deploy/stackportal/entrypoint.sh /usr/local/bin/portal-entrypoint
EXPOSE 5050
ENTRYPOINT ["/usr/local/bin/portal-entrypoint"]
CMD ["waitress-serve", "--listen=0.0.0.0:5050", "--threads=8", "--max-request-body-size=528482304", "stackportal.wsgi:application"]

FROM python:3.12-slim-bookworm AS common-plugin
WORKDIR /build
COPY deploy/stackportal/requirements-integrations.txt .
RUN pip install --no-cache-dir --target /artifact/deps -r requirements-integrations.txt
COPY portal_integrations /artifact/deps/portal_integrations
COPY config.py /artifact/deps/config.py
COPY services/settings.py services/runtime.py services/sanitize.py services/ai.py services/document_ai.py services/rag_engine.py /artifact/deps/services/

FROM common-plugin AS bridge-build
COPY deploy/stackportal/requirements-bridge.txt .
RUN pip install --no-cache-dir --target /artifact/deps -r requirements-bridge.txt \
    && apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng \
    && mkdir -p /artifact/ocr/bin /artifact/ocr/lib /artifact/ocr/share \
    && cp /usr/bin/tesseract /artifact/ocr/bin/tesseract-real \
    && cp -R /usr/share/tesseract-ocr/5/tessdata/. /artifact/ocr/share/ \
    && ldd /usr/bin/tesseract | awk '/=> \/.*\(0x/ {print $3}' | xargs -r -I '{}' cp -L '{}' /artifact/ocr/lib/ \
    && rm -f /artifact/ocr/lib/libc.so.6 /artifact/ocr/lib/libm.so.6 /artifact/ocr/lib/libpthread.so.0 \
             /artifact/ocr/lib/libdl.so.2 /artifact/ocr/lib/librt.so.1 \
    && rm -rf /var/lib/apt/lists/*
COPY deploy/stackportal/tesseract /artifact/ocr/bin/tesseract
COPY services/converter.py services/ocr.py /artifact/deps/services/
RUN pip install --no-cache-dir --target /artifact/deps 'Authlib>=1.6,<2'
COPY workspace /artifact/deps/workspace
COPY stackbridge /artifact/deps/stackbridge
COPY version.py VERSION /artifact/deps/
COPY services/bookstack.py /artifact/deps/services/
COPY templates/django /artifact/v2/templates/django
COPY static /artifact/v2/static
COPY portal_plugins/bridge /artifact

FROM common-plugin AS ai-build
COPY portal_plugins/ai /artifact

FROM common-plugin AS learn-build
COPY portal_plugins/learn /artifact

FROM scratch AS bridge
COPY --from=bridge-build /artifact /module

FROM scratch AS ai
COPY --from=ai-build /artifact /module

FROM scratch AS learn
COPY --from=learn-build /artifact /module
