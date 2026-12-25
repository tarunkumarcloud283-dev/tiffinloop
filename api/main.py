"""TiffinLoop API: the web app that Cloud Run starts."""
import os

from flask import Flask, jsonify, send_from_directory

import menu
import orders
import payments

app = Flask(__name__, static_folder="static", static_url_path="/static")

app.register_blueprint(menu.bp)
app.register_blueprint(orders.bp)
app.register_blueprint(payments.bp)

# The website shows a section only when its feature is listed here.
FEATURES = ["menu", "orders", "payments"]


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
