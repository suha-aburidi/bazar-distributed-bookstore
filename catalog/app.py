
from flask import Flask, jsonify
from database import init_db, get_books_by_topic, get_book_by_id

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


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
