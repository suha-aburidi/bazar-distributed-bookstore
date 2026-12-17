
import logging
from threading import Lock

import requests
from flask import Flask, jsonify, request


app = Flask(__name__)
app.logger.setLevel(logging.INFO)

CATALOG_1 = "http://127.0.0.1:5001"
CATALOG_2 = "http://127.0.0.1:5003"

events = []
blocked_books = {}
state_lock = Lock()


def get_catalog_states(book_id):
    """Read the current book state from both replicas."""

    states = []

    for url in (CATALOG_1, CATALOG_2):
        try:
            response = requests.get(
                f"{url}/info/{book_id}",
                timeout=2
            )

            response.raise_for_status()
            states.append(response.json())

        except (requests.RequestException, ValueError):
            states.append(None)

    return states


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "service": "mock-frontend",
        "status": "running"
    }), 200


@app.route(
    "/internal/cache/invalidate/<int:book_id>",
    methods=["POST"]
)
def invalidate(book_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid data"}), 400

    operation_id = data.get("operation_id")

    if not isinstance(operation_id, str) or not operation_id:
        return jsonify({
            "error": "Missing operation_id"
        }), 400

    with state_lock:
        states = get_catalog_states(book_id)

        blocked_books.setdefault(
            book_id, set()
        ).add(operation_id)

        events.append({
            "action": "invalidate",
            "book_id": book_id,
            "operation_id": operation_id,
            "catalog1": states[0],
            "catalog2": states[1]
        })

    app.logger.info(
        "INVALIDATE book_id=%d operation_id=%s",
        book_id,
        operation_id
    )

    return jsonify({
        "operation_id": operation_id
    }), 200


@app.route(
    "/internal/cache/release/<int:book_id>",
    methods=["POST"]
)
def release(book_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid data"}), 400

    operation_id = data.get("operation_id")

    if not isinstance(operation_id, str) or not operation_id:
        return jsonify({
            "error": "Missing operation_id"
        }), 400

    with state_lock:
        states = get_catalog_states(book_id)

        replicas_match = (
            states[0] is not None
            and states[0] == states[1]
        )

        events.append({
            "action": "release",
            "book_id": book_id,
            "operation_id": operation_id,
            "catalog1": states[0],
            "catalog2": states[1],
            "replicas_match": replicas_match
        })

        if not replicas_match:
            return jsonify({
                "error": "Replicas do not match"
            }), 409

        if book_id in blocked_books:
            blocked_books[book_id].discard(operation_id)

            if not blocked_books[book_id]:
                del blocked_books[book_id]

    app.logger.info(
        "RELEASE book_id=%d operation_id=%s",
        book_id,
        operation_id
    )

    return jsonify({
        "operation_id": operation_id
    }), 200


@app.route("/events", methods=["GET"])
def get_events():
    with state_lock:
        return jsonify({
            "events": events,
            "blocked_books": {
                str(book_id): sorted(operation_ids)
                for book_id, operation_ids
                in blocked_books.items()
            }
        }), 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5090)
