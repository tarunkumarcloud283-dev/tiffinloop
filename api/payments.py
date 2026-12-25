"""POST /api/orders/<id>/pay: charge by UPI and keep an encrypted invoice."""
import datetime
import hashlib
import hmac
import json
import os
import re

import sqlalchemy
from flask import Blueprint, jsonify, request
from google.cloud import storage

from common import log, publish_event
from db import engine
from orders import valid_uuid

bp = Blueprint("payments", __name__)
UPI_PATTERN = re.compile(r"^[a-zA-Z0-9._-]{2,50}@[a-zA-Z]{2,30}$")

_storage = None


def storage_client():
    global _storage
    if _storage is None:
        _storage = storage.Client()
    return _storage


def charge(order_id, amount, upi_id):
    """Stand-in for a real payment gateway. It signs each charge with the merchant
    key from Secret Manager, the way real gateways sign requests."""
    if upi_id.lower().startswith("fail"):
        return None
    key = os.environ["PAYMENT_KEY"].encode("utf-8")
    signature = hmac.new(key, f"{order_id}:{amount}:{upi_id}".encode("utf-8"), hashlib.sha256)
    return "pay_" + signature.hexdigest()[:16]


@bp.post("/api/orders/<order_id>/pay")
def pay(order_id):
    if not valid_uuid(order_id):
        return jsonify(error="No order with that ID."), 404
    upi_id = str((request.get_json(silent=True) or {}).get("upi_id", "")).strip()
    if not UPI_PATTERN.match(upi_id):
        return jsonify(error="Enter a UPI ID like yourname@okbank."), 400

    with engine().begin() as conn:
        order = conn.execute(
            sqlalchemy.text(
                "SELECT id, customer_name, office, dish, quantity, amount, status "
                "FROM orders WHERE id = CAST(:id AS UUID) FOR UPDATE"
            ),
            {"id": order_id},
        ).first()
        if order is None:
            return jsonify(error="No order with that ID."), 404
        if order.status != "placed":
            return jsonify(error="This order is already paid."), 409

        payment_ref = charge(order_id, order.amount, upi_id)
        if payment_ref is None:
            log("payment_failed", severity="WARNING", order_id=order_id, amount=order.amount)
            return jsonify(error="Payment declined. Try another UPI ID."), 402

        conn.execute(
            sqlalchemy.text(
                "UPDATE orders SET status = 'paid', payment_ref = :ref, updated_at = now() "
                "WHERE id = CAST(:id AS UUID)"
            ),
            {"ref": payment_ref, "id": order_id},
        )

    invoice = {
        "invoice_for": order_id,
        "customer": order.customer_name,
        "office": order.office,
        "dish": order.dish,
        "quantity": order.quantity,
        "amount_inr": order.amount,
        "payment_ref": payment_ref,
        "paid_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    invoice_name = f"invoices/{order_id}.json"
    try:
        storage_client().bucket(os.environ["INVOICE_BUCKET"]).blob(invoice_name).upload_from_string(
            json.dumps(invoice, indent=2), content_type="application/json"
        )
    except Exception as error:  # The payment went through, so keep the order paid and raise an alert.
        log("invoice_write_failed", severity="ERROR", order_id=order_id, error=str(error))
        invoice_name = None

    log("payment_succeeded", order_id=order_id, amount=order.amount, payment_ref=payment_ref)
    publish_event(
        "order_paid",
        {
            "order_id": order_id,
            "dish": order.dish,
            "quantity": order.quantity,
            "amount": order.amount,
            "office": order.office,
        },
    )
    return jsonify(status="paid", payment_ref=payment_ref, invoice=invoice_name)
