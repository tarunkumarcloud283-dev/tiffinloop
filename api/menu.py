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
