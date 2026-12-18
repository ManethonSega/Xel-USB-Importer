# Build-time acquisition only. The resulting OCI archive is installed offline.
# Pin base digest and OS package versions and include an SBOM at Run 5.
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends \
    gddrescue sleuthkit testdisk ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/xel-importer
COPY requirements.lock ./
RUN python -m pip install --no-cache-dir -r requirements.lock
COPY xel_importer ./xel_importer
COPY deployment/standalone/qualify.py ./qualify.py
RUN for tool in ddrescue mmls fls icat testdisk photorec; do command -v "$tool" || exit 1; done \
    && mkdir -p /var/lib/xel-importer && chown 10001:10001 /var/lib/xel-importer && chmod 0700 /var/lib/xel-importer
USER 10001:10001
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/opt/xel-importer
ENTRYPOINT ["python","-m","xel_importer","--state","/var/lib/xel-importer"]
# Deliberately no default live configuration. Operator initialization and
# protected TLS/mount configuration are deployment-specific.
CMD ["--help"]
