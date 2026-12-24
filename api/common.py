import json
import os
import sys
import threading

_publisher = None
_publisher_lock = threading.Lock()


def log(event, severity="INFO", **fields):
    """Write one structured log line. Cloud Logging stores it as jsonPayload."""
    entry = {"severity": severity, "event": event, **fields}
    print(json.dumps(entry, default=str), file=sys.stdout, flush=True)


def publish_event(event_type, payload):
    """Send an order event to Pub/Sub. Does nothing until EVENTS_TOPIC is set (Module 9)."""
    topic = os.environ.get("EVENTS_TOPIC")
    if not topic:
        return
    global _publisher
    try:
        with _publisher_lock:
            if _publisher is None:
                from google.cloud import pubsub_v1

                _publisher = pubsub_v1.PublisherClient()
        message = json.dumps({"type": event_type, **payload}, default=str).encode("utf-8")
        _publisher.publish(topic, message, event_type=event_type).result(timeout=10)
    except Exception as error:  # The order is already saved, so log and carry on.
        log("event_publish_failed", severity="ERROR", event_type=event_type, error=str(error))
