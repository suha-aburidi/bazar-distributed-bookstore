
import logging
import os
import sqlite3

import requests
from flask import Flask, jsonify

from database import init_db, save_order, get_orders

app = Flask(__name__)

# Configure logging for order service operations.
app.logger.setLevel(logging.INFO)

# Use the Docker service name when running inside Docker Compose.
# The environment variable also allows local testing.
CATALOG_URL = os.environ.get(
    "CATALOG_URL",
    "http://catalog:5001"
)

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
    """Purchase one copy of a book and record the order."""
    app.logger.info("Purchase requested for book ID: %d", book_id)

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

        # Atomically decrement stock by one copy.
        # The catalog service rejects the update if stock is insufficient.
        stock_response = requests.patch(
            f"{CATALOG_URL}/stock/{book_id}",
            json={"delta": -1},
            timeout=5
        )

        if stock_response.status_code == 404:
            return jsonify({
                "error": "Book not found"
            }), 404

        if stock_response.status_code == 409:
            app.logger.warning(
                "Purchase rejected: book %d is out of stock",
                book_id
            )
            return jsonify({
                "error": "Book is out of stock"
            }), 409

        stock_response.raise_for_status()

        # Store the successful purchase in the SQLite database.
        try:
            order_id = save_order(
                book_id=book_id,
                book_title=book["title"],
                price=book["price"]
            )

        except sqlite3.Error:
            app.logger.exception(
                "Failed to save order for book ID: %d",
                book_id
            )

            # Compensating action:
            # Restore the stock if saving the order fails.
            try:
                restore_response = requests.patch(
                    f"{CATALOG_URL}/stock/{book_id}",
                    json={"delta": 1},
                    timeout=5
                )

                restore_response.raise_for_status()

                app.logger.info(
                    "Stock restored for book ID: %d",
                    book_id
                )

            except requests.exceptions.RequestException:
                app.logger.exception(
                    "CRITICAL: Failed to restore stock for book ID: %d",
                    book_id
                )

            return jsonify({
                "error": "Failed to save order"
            }), 500

        app.logger.info(
            "Purchase completed: order ID %d, book ID %d",
            order_id,
            book_id
        )

        return jsonify({
            "message": "Purchase completed successfully",
            "order_id": order_id,
            "book_id": book_id,
            "title": book["title"],
            "price": book["price"],
            "quantity": 1,
            "status": "success"
        }), 200

    except requests.exceptions.RequestException:
        app.logger.exception(
            "Catalog communication failed for book %d",
            book_id
        )
        return jsonify({
            "error": "Catalog service unavailable"
        }), 503

    except (KeyError, ValueError, TypeError):
        app.logger.exception(
            "Invalid catalog response for book %d",
            book_id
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


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5002"))
    app.run(host="0.0.0.0", port=port)