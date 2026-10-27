
from flask import Flask, jsonify, request
from database import (
    init_db,
    get_books_by_topic,
    get_book_by_id,
    update_book_price,
    update_book_stock
)

app = Flask(__name__)

# Initialize the database when the service starts
init_db()


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "service": "catalog",
        "status": "running"
    }), 200


@app.route("/search/<path:topic>", methods=["GET"])
def search_books(topic):
    """Search for books by topic."""
    books = get_books_by_topic(topic)

    return jsonify({
        "topic": topic,
        "books": books
    }), 200


@app.route("/info/<int:book_id>", methods=["GET"])
def book_info(book_id):
    """Retrieve information about a specific book."""
    book = get_book_by_id(book_id)

    if book is None:
        return jsonify({
            "error": "Book not found"
        }), 404

    return jsonify(book), 200


@app.route("/price/<int:book_id>", methods=["PATCH"])
def change_price(book_id):
    """Update the price of a book."""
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

    book = update_book_price(book_id, new_price)

    if book is None:
        return jsonify({
            "error": "Book not found"
        }), 404

    return jsonify({
        "message": "Price updated successfully",
        "book": book
    }), 200


@app.route("/stock/<int:book_id>", methods=["PATCH"])
def change_stock(book_id):
    """Atomically update the stock of a book."""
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

    book, error = update_book_stock(book_id, delta)

    if error == "not_found":
        return jsonify({
            "error": "Book not found"
        }), 404

    if error == "insufficient_stock":
        return jsonify({
            "error": "Insufficient stock"
        }), 409

    return jsonify({
        "message": "Stock updated successfully",
        "book": book
    }), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
