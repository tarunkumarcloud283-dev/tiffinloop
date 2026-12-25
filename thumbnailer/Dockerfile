FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Eventarc sends each new upload as a CloudEvent over HTTP.
CMD exec functions-framework --target=make_thumbnail --signature-type=cloudevent --port=$PORT
