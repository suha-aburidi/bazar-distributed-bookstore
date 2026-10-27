
import os

import requests
from flask import Flask, jsonify

app = Flask(__name__)

# Docker Compose resolves "catalog" to the catalog service container.
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:5001")
REQUEST_TIMEOUT = 5


@app.route("/health", methods=["GET"])
def health():
    """Check whether the frontend service is running."""
    return jsonify({
        "service": "frontend",
        "status": "running"
    }), 200


@app.route("/search/<path:topic>", methods=["GET"])
def search_books(topic):
    """Forward a book search request to the catalog service."""
    try:
        response = requests.get(
            f"{CATALOG_URL}/search/{topic}",
            timeout=REQUEST_TIMEOUT
        )

        return jsonify(response.json()), response.status_code

    except requests.exceptions.RequestException:
        return jsonify({
            "error": "Catalog service is unavailable"
        }), 503

    except ValueError:
        return jsonify({
            "error": "Invalid response from catalog service"
        }), 502


@app.route("/info/<int:book_id>", methods=["GET"])
def book_info(book_id):
    """Forward a book information request to the catalog service."""
    try:
        response = requests.get(
            f"{CATALOG_URL}/info/{book_id}",
            timeout=REQUEST_TIMEOUT
        )

        return jsonify(response.json()), response.status_code

    except requests.exceptions.RequestException:
        return jsonify({
            "error": "Catalog service is unavailable"
        }), 503

    except ValueError:
        return jsonify({
            "error": "Invalid response from catalog service"
        }), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
