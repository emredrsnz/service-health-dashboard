FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tini \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY fetch_and_render.py .
COPY config.json .
COPY collectors/ ./collectors/
COPY templates/ ./templates/
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh && mkdir -p /app/public

RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

ENV CONFIG_PATH="/app/config.json" \
    REFRESH_SECONDS="600" \
    OUTPUT_DIR="/app/public" \
    TEMPLATE_DIR="/app/templates" \
    PORT="8080"

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/', timeout=3)" || exit 1

ENTRYPOINT ["tini", "--"]
CMD ["./entrypoint.sh"]
