FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir webauthn==3.0.1 reportlab pillow yt-dlp \
 && (pip install --no-cache-dir cookidoo-mcp || echo 'cookidoo-mcp no instalado: el envío a Cookidoo quedará desactivado') \
 && useradd -r -u 10001 -m recetas && mkdir /data && chown recetas /data
RUN (apt-get update && apt-get install -y --no-install-recommends chromium fonts-liberation && rm -rf /var/lib/apt/lists/*) || echo 'chromium no instalado: Facebook se leerá solo si la página lo permite'
WORKDIR /app
COPY app/ /app/
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data PORT=8080
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/healthz',timeout=3)"
ENTRYPOINT ["/entrypoint.sh"]
