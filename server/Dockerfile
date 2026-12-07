FROM mcr.microsoft.com/playwright/python:v1.49.0-jammy
WORKDIR /app
COPY index.html sw.js manifest.webmanifest ./
COPY icons ./icons
COPY server/runner.py ./server/runner.py
ENV APP_DIR=/app HEALTH_PORT=8787
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s CMD python3 -c "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8787/health').status==200 else 1)"
CMD ["python3", "server/runner.py"]
