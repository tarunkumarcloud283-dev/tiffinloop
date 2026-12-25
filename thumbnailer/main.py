"""""Makes a small thumbnail for every photo a chef uploads.

Eventarc calls this service each time a new object lands in the uploads bucket.
"""""
import io
import json
import os
import sys

import functions_framework
from google.cloud import storage
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_SIDE = 480
_storage = storage.Client()


def log(event, severity="INFO", **fields):
    print(json.dumps({"severity": severity, "event": event, **fields}), file=sys.stdout, flush=True)


@functions_framework.cloud_event
def make_thumbnail(cloud_event):
    data = cloud_event.data
    bucket_name = data["bucket"]
    name = data["name"]
    if not data.get("contentType", "").startswith("image/"):
        log("skipped_not_an_image", object=name)
        return

    parts = name.split("/")
    if len(parts) != 2:
        log("skipped_unexpected_name", object=name)
        return
    dish_id, filename = parts
    stem = filename.rsplit(".", 1)[0]

    source = _storage.bucket(bucket_name).blob(name).download_as_bytes()
    try:
        with Image.open(io.BytesIO(source)) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((MAX_SIDE, MAX_SIDE))
            output = io.BytesIO()
            image.convert("RGB").save(output, format="JPEG", quality=82)
    except (UnidentifiedImageError, OSError) as error:
        # A broken file would fail on every retry, so log it and stop here.
        log("skipped_unreadable_image", severity="WARNING", object=name, error=str(error))
        return

    thumb_name = f"thumbs/{dish_id}/{stem}.jpg"
    thumb = _storage.bucket(os.environ["PHOTO_BUCKET"]).blob(thumb_name)
    thumb.cache_control = "public, max-age=86400"
    thumb.upload_from_string(output.getvalue(), content_type="image/jpeg")
    log("thumbnail_created", source=name, thumbnail=thumb_name, bytes=len(output.getvalue()))
