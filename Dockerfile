FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DOCS_DB=/data/docs.db

WORKDIR /app

COPY requirements.txt .
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir playwright \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

COPY sap_docs_pipeline ./sap_docs_pipeline

VOLUME ["/data"]

ENTRYPOINT ["python", "-m", "sap_docs_pipeline"]
CMD ["serve"]
