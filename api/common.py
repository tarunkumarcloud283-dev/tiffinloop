import json
import os
import sys
import threading

_publisher = None
_publisher_lock = threading.Lock()


def log(event, severity="INFO", **fields):
    """Write one structured log line. Cloud Logging stores it as jsonPayload."""
    entry = {"severity": severity, "event": event, **fields}
    print(json.dumps(entry, default=str), file=sys.stdout, flush=True)


def publish_event(event_type, payload):
    """Send an order event to Pub/Sub. Does nothing until EVENTS_TOPIC is set (Module 9)."""
    topic = os.environ.get("EVENTS_TOPIC")
    if not topic:
        return
    global _publisher
    try:
        with _publisher_lock:
            if _publisher is None:
                from google.cloud import pubsub_v1

                _publisher = pubsub_v1.PublisherClient()
        message = json.dumps({"type": event_type, **payload}, default=str).encode("utf-8")
        _publisher.publish(topic, message, event_type=event_type).result(timeout=10)
    except Exception as error:  # The order is already saved, so log and carry on.
        log("event_publish_failed", severity="ERROR", event_type=event_type, error=str(error))
```

**`api/menu.py`**: a new file. It reads `menu.json` from the bucket and lets browsers cache it for a minute.

```python
"""GET /api/menu: today's menu, read from the private menu bucket."""
import json
import os

from flask import Blueprint, jsonify
from google.cloud import storage

bp = Blueprint("menu", __name__)

_storage = None


def storage_client():
    global _storage
    if _storage is None:
        _storage = storage.Client()
    return _storage


def load_menu():
    blob = storage_client().bucket(os.environ["MENU_BUCKET"]).blob("menu.json")
    return json.loads(blob.download_as_text())


@bp.get("/api/menu")
def get_menu():
    response = jsonify(load_menu())
    response.headers["Cache-Control"] = "public, max-age=60"
    return response
```

**`api/main.py`**: replace everything with this. It adds the menu and lists `menu` as a live feature.

```python
"""TiffinLoop API: the web app that Cloud Run starts."""
import os

from flask import Flask, jsonify, send_from_directory

import menu

app = Flask(__name__, static_folder="static", static_url_path="/static")

app.register_blueprint(menu.bp)

# The website shows a section only when its feature is listed here.
FEATURES = ["menu"]


@app.get("/")
def home():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/health")
def health():
    return jsonify(
        service="tiffin-api",
        env=os.environ.get("APP_ENV", "dev"),
        revision=os.environ.get("K_REVISION", "local"),
        features=FEATURES,
    )
