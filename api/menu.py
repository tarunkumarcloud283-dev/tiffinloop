"""GET /api/menu: today's menu from the private menu bucket, cached in Memorystore."""
import json
import os

from flask import Blueprint, jsonify
from google.cloud import storage

from common import log

bp = Blueprint("menu", __name__)
CACHE_KEY = "tiffinloop:menu"
CACHE_SECONDS = 60

_storage = None
_redis = None


def storage_client():
    global _storage
    if _storage is None:
        _storage = storage.Client()
    return _storage


def redis_client():
    """Return a Redis client, or None until REDIS_HOST is set (Module 12)."""
    global _redis
    host = os.environ.get("REDIS_HOST")
    if not host:
        return None
    if _redis is None:
        import redis

        _redis = redis.Redis(
            host=host,
            port=6379,
            password=os.environ.get("REDIS_AUTH") or None,
            socket_timeout=1,
            socket_connect_timeout=1,
        )
    return _redis


def read_menu_from_bucket():
    blob = storage_client().bucket(os.environ["MENU_BUCKET"]).blob("menu.json")
    return json.loads(blob.download_as_text())


def load_menu():
    cache = redis_client()
    if cache is not None:
        try:
            cached = cache.get(CACHE_KEY)
            if cached:
                return json.loads(cached)
        except Exception as error:
            log("cache_unavailable", severity="WARNING", error=str(error))
            cache = None
    menu = read_menu_from_bucket()
    if cache is not None:
        try:
            cache.setex(CACHE_KEY, CACHE_SECONDS, json.dumps(menu))
        except Exception as error:
            log("cache_unavailable", severity="WARNING", error=str(error))
    return menu


@bp.get("/api/menu")
def get_menu():
    response = jsonify(load_menu())
    response.headers["Cache-Control"] = "public, max-age=60"
    return response
