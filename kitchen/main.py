"""Kitchen screen: shows paid orders the moment they arrive on Pub/Sub."""
import collections
import datetime
import html
import json
import os
import sys
import threading

from flask import Flask, jsonify
from google.cloud import pubsub_v1

app = Flask(__name__)
ORDERS = collections.deque(maxlen=50)
STATE = {"listening": False, "received": 0}
LOCK = threading.Lock()
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def log(event, severity="INFO", **fields):
    print(json.dumps({"severity": severity, "event": event, **fields}), file=sys.stdout, flush=True)


def handle(message):
    try:
        event = json.loads(message.data.decode("utf-8"))
        event_type = event["type"]
    except (UnicodeDecodeError, ValueError, KeyError, TypeError):
        # Not an order event. Nack it: after 5 attempts Pub/Sub moves it to the dead-letter topic.
        log("bad_message", severity="WARNING", message_id=message.message_id)
        message.nack()
        return
    if event_type == "order_paid":
        with LOCK:
            ORDERS.appendleft(
                {
                    "time": datetime.datetime.now(IST).strftime("%H:%M"),
                    "order_id": str(event.get("order_id", ""))[:8],
                    "dish": event.get("dish", "?"),
                    "quantity": event.get("quantity", "?"),
                    "office": event.get("office", "?"),
                }
            )
            STATE["received"] += 1
        log("order_received", order_id=event.get("order_id"), dish=event.get("dish"))
    message.ack()


def listen():
    subscriber = pubsub_v1.SubscriberClient()
    subscription = os.environ["KITCHEN_SUBSCRIPTION"]
    future = subscriber.subscribe(
        subscription, callback=handle, flow_control=pubsub_v1.types.FlowControl(max_messages=20)
    )
    STATE["listening"] = True
    log("listening", subscription=subscription)
    try:
        future.result()
    except Exception as error:
        STATE["listening"] = False
        log("listener_stopped", severity="ERROR", error=str(error))


threading.Thread(target=listen, daemon=True).start()


@app.get("/")
def screen():
    with LOCK:
        rows = "".join(
            "<tr><td>{time}</td><td>{order_id}</td><td>{quantity} × {dish}</td><td>{office}</td></tr>".format(
                **{key: html.escape(str(value)) for key, value in order.items()}
            )
            for order in ORDERS
        )
    if not rows:
        rows = '<tr><td colspan="4">No paid orders yet. They appear here as soon as customers pay.</td></tr>'
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="refresh" content="10">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TiffinLoop kitchen</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 24px; background: #111827; color: #f9fafb; }}
h1 {{ color: #f59e0b; }}
table {{ border-collapse: collapse; width: 100%; font-size: 1.2rem; }}
td, th {{ border-bottom: 1px solid #374151; padding: 10px; text-align: left; }}
</style></head>
<body><h1>Kitchen: cook these</h1>
<table><tr><th>Paid at</th><th>Order</th><th>Tiffins</th><th>Deliver to</th></tr>{rows}</table>
<p>Refreshes every 10 seconds. Pod {html.escape(os.environ.get("HOSTNAME", "local"))}.</p>
</body></html>"""


@app.get("/healthz")
def healthz():
    status = 200 if STATE["listening"] else 503
    return jsonify(listening=STATE["listening"], received=STATE["received"]), status
