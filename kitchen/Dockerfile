FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# One worker, so the Pub/Sub listener and the web page share the same order list.
CMD exec gunicorn --bind :8080 --workers 1 --threads 8 main:app
