"""Customer reviews, stored as documents in Firestore."""
import re

from flask import Blueprint, jsonify, request
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from common import log

bp = Blueprint("reviews", __name__)
DISH_ID = re.compile(r"^[a-z0-9-]{2,40}$")

_db = None


def db():
    global _db
    if _db is None:
        _db = firestore.Client()
    return _db


def review_json(snapshot):
    review = snapshot.to_dict()
    created = review.get("created_at")
    review["created_at"] = created.isoformat() if created else None
    review["id"] = snapshot.id
    return review


@bp.post("/api/reviews")
def add_review():
    body = request.get_json(silent=True) or {}
    name = str(body.get("name", "")).strip()[:40]
    dish_id = str(body.get("dish_id", "")).strip()
    comment = str(body.get("comment", "")).strip()[:500]
    try:
        rating = int(body.get("rating", 0))
    except (TypeError, ValueError):
        rating = 0
    if not name or not comment or not DISH_ID.match(dish_id) or not 1 <= rating <= 5:
        return jsonify(error="Send your name, a dish, a rating from 1 to 5 and a comment."), 400

    _, ref = db().collection("reviews").add(
        {
            "name": name,
            "dish_id": dish_id,
            "rating": rating,
            "comment": comment,
            "created_at": firestore.SERVER_TIMESTAMP,
        }
    )
    log("review_added", review_id=ref.id, dish_id=dish_id, rating=rating)
    return jsonify(id=ref.id), 201


@bp.get("/api/reviews")
def list_reviews():
    dish_id = request.args.get("dish_id", "")
    reviews = db().collection("reviews")
    if dish_id:
        # An equality filter needs no extra index; sort the few results here.
        snapshots = reviews.where(filter=FieldFilter("dish_id", "==", dish_id)).limit(50).stream()
        items = sorted((review_json(s) for s in snapshots), key=lambda r: r["created_at"] or "", reverse=True)
        return jsonify(items[:20])
    snapshots = reviews.order_by("created_at", direction=firestore.Query.DESCENDING).limit(20).stream()
    return jsonify([review_json(s) for s in snapshots])
