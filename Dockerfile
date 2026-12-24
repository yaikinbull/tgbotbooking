FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN --mount=type=secret,id=cloud_ca,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir -r requirements.txt && useradd --create-home app && mkdir data && chown app data
COPY --chown=app:app config.py .
COPY --chown=app:app bot bot
COPY --chown=app:app services services
COPY --chown=app:app database database
USER app
CMD ["python", "-m", "bot"]
