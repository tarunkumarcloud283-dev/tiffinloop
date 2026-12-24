"""POST /api/orders and GET /api/orders/<id>: orders saved in Cloud SQL."""
import uuid

import sqlalchemy
from flask import Blueprint, jsonify, request

from common import log, publish_event
from db import engine
from menu import load_menu

bp = Blueprint("orders", __name__)

COLUMNS = "id, customer_name, phone, office, dish, quantity, amount, status, created_at"


def order_json(row):
    order = dict(row._mapping)
    order["id"] = str(order["id"])
    order["created_at"] = order["created_at"].isoformat()
    return order


def valid_uuid(value):
    try:
        uuid.UUID(value)
        return True
    except ValueError:
        return False


@bp.post("/api/orders")
def place_order():
    body = request.get_json(silent=True) or {}
    name = str(body.get("customer_name", "")).strip()[:60]
    phone = str(body.get("phone", "")).strip()[:15]
    office = str(body.get("office", "")).strip()[:120]
    dish_id = str(body.get("dish_id", "")).strip()
    try:
        quantity = int(body.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 0

    dishes = {dish["id"]: dish for dish in load_menu()["dishes"]}
    if not (name and phone and office) or dish_id not in dishes or not 1 <= quantity <= 20:
        return jsonify(error="Send your name, phone, office, a dish from today's menu and 1 to 20 tiffins."), 400

    dish = dishes[dish_id]
    order_id = str(uuid.uuid4())
    amount = dish["price"] * quantity
    with engine().begin() as conn:
        row = conn.execute(
            sqlalchemy.text(
                "INSERT INTO orders (id, customer_name, phone, office, dish, quantity, amount) "
                "VALUES (CAST(:id AS UUID), :name, :phone, :office, :dish, :quantity, :amount) "
                f"RETURNING {COLUMNS}"
            ),
            {
                "id": order_id,
                "name": name,
                "phone": phone,
                "office": office,
                "dish": dish["name"],
                "quantity": quantity,
                "amount": amount,
            },
        ).one()

    log("order_placed", order_id=order_id, dish=dish["name"], quantity=quantity, amount=amount)
    publish_event(
        "order_placed",
        {"order_id": order_id, "dish": dish["name"], "quantity": quantity, "amount": amount, "office": office},
    )
    return jsonify(order_json(row)), 201


@bp.get("/api/orders/<order_id>")
def get_order(order_id):
    if not valid_uuid(order_id):
        return jsonify(error="No order with that ID."), 404
    with engine().connect() as conn:
        row = conn.execute(
            sqlalchemy.text(f"SELECT {COLUMNS} FROM orders WHERE id = CAST(:id AS UUID)"),
            {"id": order_id},
        ).first()
    if row is None:
        return jsonify(error="No order with that ID."), 404
    return jsonify(order_json(row))
