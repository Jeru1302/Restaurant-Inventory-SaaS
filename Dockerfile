FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5000

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app.py schema.sql ./
COPY templates/ ./templates/
COPY static/ ./static/
COPY docker-entrypoint.sh ./docker-entrypoint.sh

RUN mkdir -p /app/instance

EXPOSE 5000

CMD ["sh", "/app/docker-entrypoint.sh"]
