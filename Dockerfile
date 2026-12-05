FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DOCS_DB=/data/docs.db

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir playwright \
    && playwright install --with-deps chromium

COPY sap_docs_pipeline ./sap_docs_pipeline

VOLUME ["/data"]

ENTRYPOINT ["python", "-m", "sap_docs_pipeline"]
CMD ["serve"]
