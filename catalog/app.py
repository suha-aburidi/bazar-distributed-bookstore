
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
    """Update the price of a book."""
    app.logger.info("Price update requested for book ID: %d", book_id)

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or "price" not in data:
        app.logger.warning(
            "Price update rejected for book ID %d: missing price",
            book_id
        )
        return jsonify({
            "error": "A price is required"
        }), 400

    new_price = data["price"]

    if (
        isinstance(new_price, bool)
        or not isinstance(new_price, (int, float))
        or not 0 <= new_price < float("inf")
    ):
        app.logger.warning(
            "Price update rejected for book ID %d: invalid price",
            book_id
        )
        return jsonify({
            "error": "Price must be a non-negative finite number"
        }), 400

    book = update_book_price(book_id, new_price)

    if book is None:
        app.logger.warning(
            "Price update failed: book ID %d not found",
            book_id
        )
        return jsonify({
            "error": "Book not found"
        }), 404

    app.logger.info(
        "Price updated successfully for book ID %d: %.2f",
        book_id,
        new_price
    )

    return jsonify({
        "message": "Price updated successfully",
        "book": book
    }), 200


@app.route("/stock/<int:book_id>", methods=["PATCH"])
def change_stock(book_id):
    """Atomically update the stock of a book."""
    app.logger.info("Stock update requested for book ID: %d", book_id)

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or "delta" not in data:
        app.logger.warning(
            "Stock update rejected for book ID %d: missing delta",
            book_id
        )
        return jsonify({
            "error": "A stock delta is required"
        }), 400

    delta = data["delta"]

    if isinstance(delta, bool) or not isinstance(delta, int):
        app.logger.warning(
            "Stock update rejected for book ID %d: invalid delta",
            book_id
        )
        return jsonify({
            "error": "Stock delta must be an integer"
        }), 400

    book, error = update_book_stock(book_id, delta)

    if error == "not_found":
        app.logger.warning(
            "Stock update failed: book ID %d not found",
            book_id
        )
        return jsonify({
            "error": "Book not found"
        }), 404

    if error == "insufficient_stock":
        app.logger.warning(
            "Stock update rejected for book ID %d: insufficient stock",
            book_id
        )
        return jsonify({
            "error": "Insufficient stock"
        }), 409

    app.logger.info(
        "Stock updated successfully for book ID %d: delta=%d, quantity=%d",
        book_id,
        delta,
        book["quantity"]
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