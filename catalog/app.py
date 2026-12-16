
import logging
import os
import requests
from threading import Lock

from flask import Flask, jsonify, request
from database import (
    init_db,
    get_books_by_topic,
    get_book_by_id,
    update_book_price,
    update_book_stock,
    sync_book
)

app = Flask(__name__)

# Replication configuration
REPLICA_ID = os.getenv("REPLICA_ID", "1")

PRIMARY_URL = os.getenv(
    "PRIMARY_URL", "http://127.0.0.1:5001"
)

BACKUP_URL = os.getenv(
    "BACKUP_URL", "http://127.0.0.1:5003"
)

IS_PRIMARY = REPLICA_ID == "1"

# Serialize concurrent write operations
write_lock = Lock()

def forward_to_primary(path, data):
    """Forward a write request from backup to primary."""
    try:
        response = requests.patch(
            f"{PRIMARY_URL}{path}",
            json=data,
            timeout=15
        )

        return jsonify(response.json()), response.status_code

    except (requests.RequestException, ValueError):
        return jsonify({
            "error": "Primary replica unavailable"
        }), 503

def backup_is_available():
    """Check backup availability before a local write."""
    try:
        response = requests.get(
            f"{BACKUP_URL}/health",
            timeout=2
        )

        return response.status_code == 200

    except requests.RequestException:
        return False


def replicate_to_backup(book):
    """Synchronize the final book state with the backup."""
    try:
        response = requests.put(
            f"{BACKUP_URL}/internal/sync/{book['id']}",
            json={
                "price": book["price"],
                "quantity": book["quantity"]
            },
            timeout=5
        )

        response.raise_for_status()

        return True

    except requests.RequestException as error:
        app.logger.error("Replication failed: %s", error)
        return False


# Enable application-level logging for catalog operations.
app.logger.setLevel(logging.INFO)

# Initialize the database when the service starts.
init_db()
app.logger.info("Catalog database initialized successfully")


@app.route("/health", methods=["GET"])
def health():
    """Check whether the catalog service is running."""
    return jsonify({
        "service": "catalog",
        "status": "running"
    }), 200


@app.route("/search/<path:topic>", methods=["GET"])
def search_books(topic):
    """Search for books by topic."""
    app.logger.info("Searching for books with topic: %s", topic)

    books = get_books_by_topic(topic)

    app.logger.info(
        "Search completed for topic '%s': %d book(s) found",
        topic,
        len(books)
    )

    return jsonify({
        "topic": topic,
        "books": books
    }), 200


@app.route("/info/<int:book_id>", methods=["GET"])
def book_info(book_id):
    """Retrieve information about a specific book."""
    app.logger.info("Book information requested for ID: %d", book_id)

    book = get_book_by_id(book_id)

    if book is None:
        app.logger.warning("Book not found: ID %d", book_id)
        return jsonify({
            "error": "Book not found"
        }), 404

    app.logger.info(
        "Book information retrieved successfully: ID %d",
        book_id
    )

    return jsonify(book), 200



@app.route("/price/<int:book_id>", methods=["PATCH"])
def change_price(book_id):
    """Update and replicate the price of a book."""

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or "price" not in data:
        return jsonify({
            "error": "A price is required"
        }), 400

    new_price = data["price"]

    if (
        isinstance(new_price, bool)
        or not isinstance(new_price, (int, float))
        or not 0 <= new_price < float("inf")
    ):
        return jsonify({
            "error": "Price must be a non-negative finite number"
        }), 400

    # Only the primary executes public write requests.
    if not IS_PRIMARY:
        return forward_to_primary(
            f"/price/{book_id}", data
        )

   
    with write_lock:
        if not backup_is_available():
            return jsonify({
                "error": "Backup replica unavailable",
                "local_update_applied": False
            }), 503

        book = update_book_price(book_id, new_price)

        if book is None:
            return jsonify({
                "error": "Book not found"
            }), 404

        if not replicate_to_backup(book):
            return jsonify({
                "error": "Replication failed",
                "local_update_applied": True
            }), 503

        app.logger.info(
            "Price updated on both replicas: book %d",
            book_id
        )

        return jsonify({
            "message": "Price updated successfully",
            "book": book
        }), 200


@app.route("/stock/<int:book_id>", methods=["PATCH"])
def change_stock(book_id):
    """Update and replicate the stock of a book."""

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or "delta" not in data:
        return jsonify({
            "error": "A stock delta is required"
        }), 400

    delta = data["delta"]

    if isinstance(delta, bool) or not isinstance(delta, int):
        return jsonify({
            "error": "Stock delta must be an integer"
        }), 400

    # Forward backup write requests to the primary.
    if not IS_PRIMARY:
        return forward_to_primary(
            f"/stock/{book_id}", data
        )

    with write_lock:
        if not backup_is_available():
            return jsonify({
                "error": "Backup replica unavailable",
                "local_update_applied": False
            }), 503

        book, error = update_book_stock(book_id, delta)

        if error == "not_found":
            return jsonify({
                "error": "Book not found"
            }), 404

        if error == "insufficient_stock":
            return jsonify({
                "error": "Insufficient stock"
            }), 409

        if not replicate_to_backup(book):
            return jsonify({
                "error": "Replication failed",
                "local_update_applied": True
            }), 503

        app.logger.info(
            "Stock updated on both replicas: book %d",
            book_id
        )

        return jsonify({
            "message": "Stock updated successfully",
            "book": book
        }), 200




@app.route("/internal/sync/<int:book_id>", methods=["PUT"])
def replicate_book(book_id):
    """Apply a replicated book update on the backup."""

    if IS_PRIMARY:
        return jsonify({
            "error": "Replication must target the backup"
        }), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid data"}), 400

    price = data.get("price")
    quantity = data.get("quantity")

    if (
        isinstance(price, bool)
        or not isinstance(price, (int, float))
        or not 0 <= price < float("inf")
        or isinstance(quantity, bool)
        or not isinstance(quantity, int)
        or quantity < 0
    ):
        return jsonify({
            "error": "Invalid price or quantity"
        }), 400

    with write_lock:
        book = sync_book(book_id, price, quantity)

    if book is None:
        return jsonify({"error": "Book not found"}), 404

    app.logger.info(
        "Replicated book %d successfully", book_id
    )

    return jsonify({
        "message": "Replication successful",
        "book": book
    }), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5001"))
    app.run(host="0.0.0.0", port=port)