
import logging
import os
import requests
from threading import Lock
import time
import uuid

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
IS_PRIMARY = REPLICA_ID in ("1", "catalog1")

PEER_URL = os.getenv(
    "PEER_URL",
    "http://127.0.0.1:5003"
    if IS_PRIMARY
    else "http://127.0.0.1:5001"
).rstrip("/")

PRIMARY_URL = (
    os.getenv("PRIMARY_URL", "http://127.0.0.1:5001")
    if IS_PRIMARY
    else PEER_URL
)

BACKUP_URL = (
    PEER_URL
    if IS_PRIMARY
    else os.getenv("BACKUP_URL", "http://127.0.0.1:5003")
)

# Frontend cache configuration
FRONTEND_URL = os.getenv(
    "FRONTEND_URL", "http://127.0.0.1:5000"
).rstrip("/")

CACHE_ENABLED = (
    os.getenv(
        "CACHE_ENABLED",
        "true" if os.getenv("FRONTEND_URL") else "false"
    ).lower() == "true"
)

# Serialize concurrent write operations
write_lock = Lock()


def forward_to_primary(path, data):
    """Forward a write request from backup to primary."""
    try:
        response = requests.patch(
            f"{PRIMARY_URL}{path}",
            json=data,
            timeout=60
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



def notify_frontend(action, book_id, operation_id):
    """Send a cache notification with acknowledgment and retry."""

    if not CACHE_ENABLED:
        return True

    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        start_time = time.perf_counter()

        try:
            response = requests.post(
                f"{FRONTEND_URL}/internal/cache/{action}/{book_id}",
                json={"operation_id": operation_id},
                timeout=3
            )

            elapsed_ms = (
                time.perf_counter() - start_time
            ) * 1000

            app.logger.info(
                "CACHE_NOTIFICATION action=%s book_id=%d "
                "operation_id=%s attempt=%d "
                "duration_ms=%.3f status=%d",
                action,
                book_id,
                operation_id,
                attempt,
                elapsed_ms,
                response.status_code
            )

            if response.status_code == 200:
                acknowledgment = response.json()

                if (
                    isinstance(acknowledgment, dict)
                    and acknowledgment.get("operation_id")
                    == operation_id
                ):
                    return True

            app.logger.warning(
                "Invalid cache acknowledgment: "
                "action=%s operation_id=%s",
                action,
                operation_id
            )

        except (requests.RequestException, ValueError) as error:
            elapsed_ms = (
                time.perf_counter() - start_time
            ) * 1000

            app.logger.error(
                "CACHE_NOTIFICATION_FAILED action=%s "
                "book_id=%d operation_id=%s attempt=%d "
                "duration_ms=%.3f error=%s",
                action,
                book_id,
                operation_id,
                attempt,
                elapsed_ms,
                error
            )

        if attempt < max_attempts:
            time.sleep(0.2)

    return False


def invalidate_cache(book_id, operation_id):
    """Invalidate cached book information."""
    return notify_frontend(
        "invalidate", book_id, operation_id
    )


def release_cache(book_id, operation_id):
    """Release the cache after successful replication."""
    return notify_frontend(
        "release", book_id, operation_id
    )




def replicate_to_backup(book):
    """Replicate and verify the final book state."""

    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.put(
                f"{BACKUP_URL}/internal/sync/{book['id']}",
                json={
                    "price": book["price"],
                    "quantity": book["quantity"]
                },
                timeout=5
            )

            if response.status_code == 200:
                result = response.json()

                if (
                    isinstance(result, dict)
                    and result.get("book") == book
                ):
                    app.logger.info(
                        "Replication verified: book_id=%d "
                        "attempt=%d",
                        book["id"],
                        attempt
                    )

                    return True

            app.logger.warning(
                "Replication acknowledgment invalid: "
                "book_id=%d attempt=%d",
                book["id"],
                attempt
            )

        except (requests.RequestException, ValueError) as error:
            app.logger.error(
                "Replication failed: book_id=%d "
                "attempt=%d error=%s",
                book["id"],
                attempt,
                error
            )

        if attempt < max_attempts:
            time.sleep(0.2)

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

        if get_book_by_id(book_id) is None:
            return jsonify({
                "error": "Book not found"
            }), 404

        operation_id = str(uuid.uuid4())

        if not invalidate_cache(book_id, operation_id):
            return jsonify({
                "error": "Cache invalidation failed",
                "local_update_applied": False
            }), 503

        book = update_book_price(book_id, new_price)

        if book is None:
            release_cache(book_id, operation_id)

            return jsonify({
                "error": "Book not found"
            }), 404

        if not replicate_to_backup(book):
            app.logger.error(
                "Replication failed: operation_id=%s",
                operation_id
            )

            return jsonify({
                "error": "Replication failed",
                "local_update_applied": True
            }), 503

        if not release_cache(book_id, operation_id):
            app.logger.error(
                "Cache release pending: book_id=%d "
                "operation_id=%s",
                book_id,
                operation_id
            )

        app.logger.info(
            "Price updated on both replicas: book %d "
            "operation_id=%s",
            book_id,
            operation_id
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

        current_book = get_book_by_id(book_id)

        if current_book is None:
            return jsonify({
                "error": "Book not found"
            }), 404

        if current_book["quantity"] + delta < 0:
            return jsonify({
                "error": "Insufficient stock"
            }), 409

        operation_id = str(uuid.uuid4())

        if not invalidate_cache(book_id, operation_id):
            return jsonify({
                "error": "Cache invalidation failed",
                "local_update_applied": False
            }), 503

        book, error = update_book_stock(book_id, delta)

        if error == "not_found":
            release_cache(book_id, operation_id)

            return jsonify({
                "error": "Book not found"
            }), 404

        if error == "insufficient_stock":
            release_cache(book_id, operation_id)

            return jsonify({
                "error": "Insufficient stock"
            }), 409

        if not replicate_to_backup(book):
            app.logger.error(
                "Replication failed: operation_id=%s",
                operation_id
            )

            return jsonify({
                "error": "Replication failed",
                "local_update_applied": True
            }), 503

        if not release_cache(book_id, operation_id):
            app.logger.error(
                "Cache release pending: book_id=%d "
                "operation_id=%s",
                book_id,
                operation_id
            )

        app.logger.info(
            "Stock updated on both replicas: book %d "
            "operation_id=%s",
            book_id,
            operation_id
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