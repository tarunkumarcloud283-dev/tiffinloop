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
