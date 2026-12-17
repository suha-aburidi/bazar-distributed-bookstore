
import logging
import os
import sqlite3
import time

import requests
from flask import Flask, jsonify, request
from threading import Lock

from database import init_db, save_order, get_orders
from database import get_order_by_id, sync_order


app = Flask(__name__)


# Replication configuration
REPLICA_ID = os.getenv("REPLICA_ID", "1")
IS_PRIMARY = REPLICA_ID in ("1", "order1")

# Peer configuration for Docker and local testing
PEER_URL = os.getenv(
    "PEER_URL",
    "http://127.0.0.1:5004"
    if IS_PRIMARY
    else "http://127.0.0.1:5002"
).rstrip("/")

PRIMARY_URL = (
    os.getenv("ORDER_PRIMARY_URL", "http://127.0.0.1:5002")
    if IS_PRIMARY
    else PEER_URL
)

BACKUP_URL = (
    PEER_URL
    if IS_PRIMARY
    else os.getenv(
        "ORDER_BACKUP_URL",
        "http://127.0.0.1:5004"
    )
)

# Serialize concurrent purchase operations
write_lock = Lock()


def forward_purchase_to_primary(book_id):
    """Forward a purchase request to the primary replica."""

    try:
        response = requests.post(
            f"{PRIMARY_URL}/purchase/{book_id}",
            timeout=200
        )

        return jsonify(response.json()), response.status_code

    except (requests.RequestException, ValueError):
        return jsonify({
            "error": "Primary replica unavailable",
            "purchase_outcome": "unknown"
        }), 503


def backup_is_available():
    """Check whether the backup is running."""

    try:
        response = requests.get(
            f"{BACKUP_URL}/health",
            timeout=2
        )

        return response.status_code == 200

    except requests.RequestException:
        return False


def replicate_to_backup(order):
    """Replicate and verify the completed order."""

    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.put(
                f"{BACKUP_URL}/internal/sync/order",
                json=order,
                timeout=5
            )

            if response.status_code == 200:
                result = response.json()

                if (
                    isinstance(result, dict)
                    and result.get("order") == order
                ):
                    app.logger.info(
                        "Order replication verified: "
                        "order_id=%d attempt=%d",
                        order["id"],
                        attempt
                    )

                    return True

            app.logger.warning(
                "Invalid order replication acknowledgment: "
                "order_id=%d attempt=%d",
                order["id"],
                attempt
            )

        except (requests.RequestException, ValueError) as error:
            app.logger.error(
                "Order replication failed: "
                "order_id=%d attempt=%d error=%s",
                order["id"],
                attempt,
                error
            )

        if attempt < max_attempts:
            time.sleep(0.2)

    return False


# Configure logging for order service operations.
app.logger.setLevel(logging.INFO)

# Use the Docker service name when running inside Docker Compose.
# The environment variable also allows local testing.
CATALOG_URL = os.environ.get(
    "CATALOG_URL",
    "http://catalog:5001"
).rstrip("/")

# Create the orders table when the service starts.
init_db()


@app.route("/health", methods=["GET"])
def health():
    """Check whether the order service is running."""

    return jsonify({
        "service": "order",
        "status": "running"
    }), 200


@app.route("/purchase/<int:book_id>", methods=["POST"])
def purchase(book_id):
    """Purchase a book and replicate the completed order."""

    if not IS_PRIMARY:
        return forward_purchase_to_primary(book_id)

    with write_lock:

        # Check backup availability before starting a purchase.
        if not backup_is_available():
            return jsonify({
                "error": "Backup replica unavailable",
                "purchase_applied": False
            }), 503

        try:
            # Retrieve book details from the catalog service.
            info_response = requests.get(
                f"{CATALOG_URL}/info/{book_id}",
                timeout=5
            )

            if info_response.status_code == 404:
                return jsonify({
                    "error": "Book not found"
                }), 404

            info_response.raise_for_status()
            book = info_response.json()

            # Decrement stock through the catalog service.
            # Catalog handles cache invalidation and replication.
            stock_response = requests.patch(
                f"{CATALOG_URL}/stock/{book_id}",
                json={"delta": -1},
                timeout=75
            )

            if stock_response.status_code == 404:
                return jsonify({
                    "error": "Book not found"
                }), 404

            if stock_response.status_code == 409:
                return jsonify({
                    "error": "Book is out of stock"
                }), 409

            stock_response.raise_for_status()

            # Use the updated book information.
            book = stock_response.json()["book"]

            # Save the successful purchase locally.
            try:
                order_id = save_order(
                    book_id=book_id,
                    book_title=book["title"],
                    price=book["price"]
                )

            except sqlite3.Error:
                app.logger.exception("Failed to save order")

                stock_restored = False

                # Restore stock if saving the order fails.
                try:
                    restore_response = requests.patch(
                        f"{CATALOG_URL}/stock/{book_id}",
                        json={"delta": 1},
                        timeout=75
                    )

                    restore_response.raise_for_status()
                    stock_restored = True

                except requests.RequestException:
                    app.logger.exception(
                        "Failed to restore stock"
                    )

                app.logger.info(
                    "Stock compensation: book_id=%d restored=%s",
                    book_id,
                    stock_restored
                )

                return jsonify({
                    "error": "Failed to save order"
                }), 500

            # Retrieve the saved order with its original ID
            # and timestamp.
            order = get_order_by_id(order_id)

            # Replicate the same order to the backup.
            if order is None or not replicate_to_backup(order):
                return jsonify({
                    "error": "Order replication failed",
                    "order_id": order_id,
                    "local_order_saved": True
                }), 503

            app.logger.info(
                "Order %d saved and replicated",
                order_id
            )

            # Preserve the original Part 1 success response.
            return jsonify({
                "message": "Purchase completed successfully",
                "order_id": order_id,
                "book_id": book_id,
                "title": book["title"],
                "price": book["price"],
                "quantity": 1,
                "status": "success"
            }), 200

        except requests.RequestException:
            app.logger.exception(
                "Catalog communication failed"
            )

            app.logger.warning(
                "Purchase outcome unknown: book_id=%d",
                book_id
            )

            return jsonify({
                "error": "Catalog service unavailable"
            }), 503

        except (KeyError, ValueError, TypeError):
            app.logger.exception(
                "Invalid catalog response"
            )

            return jsonify({
                "error": "Invalid catalog response"
            }), 502


@app.route("/orders", methods=["GET"])
def list_orders():
    """Retrieve the purchase history from SQLite."""

    orders = get_orders()

    return jsonify({
        "orders": orders,
        "count": len(orders)
    }), 200


@app.route("/internal/sync/order", methods=["PUT"])
def replicate_order():
    """Apply a replicated order on the backup replica."""

    if IS_PRIMARY:
        return jsonify({
            "error": "Replication must target the backup"
        }), 403

    order = request.get_json(silent=True)

    required_fields = {
        "id",
        "book_id",
        "book_title",
        "price",
        "quantity",
        "status",
        "created_at"
    }

    if not isinstance(order, dict):
        return jsonify({
            "error": "Invalid order data"
        }), 400

    if set(order.keys()) != required_fields:
        return jsonify({
            "error": "Invalid order fields"
        }), 400

    if any(
        type(order[field]) is not int or order[field] <= 0
        for field in ("id", "book_id", "quantity")
    ):
        return jsonify({
            "error": "Invalid order identifiers or quantity"
        }), 400

    if (
        type(order["price"]) not in (int, float)
        or not 0 <= order["price"] < float("inf")
    ):
        return jsonify({
            "error": "Invalid price"
        }), 400

    if any(
        not isinstance(order[field], str) or not order[field]
        for field in ("book_title", "status", "created_at")
    ):
        return jsonify({
            "error": "Invalid order text fields"
        }), 400

    with write_lock:
        try:
            saved_order = sync_order(order)

        except ValueError:
            return jsonify({
                "error": "Conflicting order data"
            }), 409

    return jsonify({
        "message": "Replication successful",
        "order": saved_order
    }), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5002"))
    app.run(host="0.0.0.0", port=port)
