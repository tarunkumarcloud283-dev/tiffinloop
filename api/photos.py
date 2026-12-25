"""Chef photo uploads, and the thumbnails customers see on the menu."""
import hmac
import os
import re
import uuid

from flask import Blueprint, Response, jsonify, request
from google.api_core.exceptions import NotFound
from google.cloud import storage

from common import log

bp = Blueprint("photos", __name__)
ALLOWED_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_BYTES = 5 * 1024 * 1024
DISH_ID = re.compile(r"^[a-z0-9-]{2,40}$")
THUMB_NAME = re.compile(r"^thumbs/[a-z0-9-]{2,40}/[a-f0-9]{32}\.jpg$")

_storage = None


def storage_client():
    global _storage
    if _storage is None:
        _storage = storage.Client()
    return _storage


@bp.post("/api/chef/photos")
def upload_photo():
    token = request.headers.get("X-Chef-Token", "")
    if not hmac.compare_digest(token.encode("utf-8"), os.environ["CHEF_TOKEN"].encode("utf-8")):
        return jsonify(error="Wrong chef token."), 403
    dish_id = request.form.get("dish_id", "")
    photo = request.files.get("photo")
    if not DISH_ID.match(dish_id) or photo is None or photo.mimetype not in ALLOWED_TYPES:
        return jsonify(error="Send a dish_id and a JPEG, PNG or WebP photo."), 400
    data = photo.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return jsonify(error="Photos must be 5 MB or smaller."), 413

    name = f"{dish_id}/{uuid.uuid4().hex}.{ALLOWED_TYPES[photo.mimetype]}"
    blob = storage_client().bucket(os.environ["UPLOAD_BUCKET"]).blob(name)
    blob.upload_from_string(data, content_type=photo.mimetype)
    log("photo_uploaded", dish_id=dish_id, object=name, bytes=len(data))
    return jsonify(uploaded=name), 201


@bp.get("/api/photos")
def list_photos():
    """The newest thumbnail for each dish, as {dish_id: url}."""
    newest = {}
    for blob in storage_client().list_blobs(os.environ["PHOTO_BUCKET"], prefix="thumbs/"):
        if not THUMB_NAME.match(blob.name):
            continue
        dish_id = blob.name.split("/")[1]
        if dish_id not in newest or blob.updated > newest[dish_id].updated:
            newest[dish_id] = blob
    return jsonify({dish_id: f"/api/photos/{blob.name}" for dish_id, blob in newest.items()})


@bp.get("/api/photos/<path:name>")
def get_photo(name):
    if not THUMB_NAME.match(name):
        return jsonify(error="No such photo."), 404
    try:
        data = storage_client().bucket(os.environ["PHOTO_BUCKET"]).blob(name).download_as_bytes()
    except NotFound:
        return jsonify(error="No such photo."), 404
    response = Response(data, mimetype="image/jpeg")
    response.headers["Cache-Control"] = "public, max-age=86400"
    return response
