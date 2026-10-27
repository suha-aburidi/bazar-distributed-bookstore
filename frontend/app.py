
import logging
import os

import requests
from flask import Flask, jsonify

app = Flask(__name__)

# Enable application-level logging for frontend operations.
app.logger.setLevel(logging.INFO)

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
    app.logger.info("Search request received for topic: %s", topic)

    try:
        response = requests.get(
            f"{CATALOG_URL}/search/{topic}",
            timeout=REQUEST_TIMEOUT
        )

        data = response.json()

        if response.status_code >= 500:
            app.logger.error(
                "Catalog search returned server error: status=%d",
                response.status_code
            )
        elif response.status_code >= 400:
            app.logger.warning(
                "Catalog search returned client error: status=%d",
                response.status_code
            )
        else:
            app.logger.info(
                "Search response received for topic '%s': status=%d",
                topic,
                response.status_code
            )

        return jsonify(data), response.status_code

    except requests.exceptions.RequestException:
        app.logger.error(
            "Catalog service unavailable during search for topic: %s",
            topic
        )
        return jsonify({
            "error": "Catalog service is unavailable"
        }), 503

    except ValueError:
        app.logger.error(
            "Invalid catalog response during search for topic: %s",
            topic
        )
        return jsonify({
            "error": "Invalid response from catalog service"
        }), 502


@app.route("/info/<int:book_id>", methods=["GET"])
def book_info(book_id):
    """Forward a book information request to the catalog service."""
    app.logger.info(
        "Book information request received for ID: %d",
        book_id
    )

    try:
        response = requests.get(
            f"{CATALOG_URL}/info/{book_id}",
            timeout=REQUEST_TIMEOUT
        )

        data = response.json()

        if response.status_code >= 500:
            app.logger.error(
                "Catalog info returned server error for book ID %d: status=%d",
                book_id,
                response.status_code
            )
        elif response.status_code == 404:
            app.logger.warning(
                "Book information request failed: book ID %d not found",
                book_id
            )
        elif response.status_code >= 400:
            app.logger.warning(
                "Catalog info returned client error for book ID %d: status=%d",
                book_id,
                response.status_code
            )
        else:
            app.logger.info(
                "Book information received successfully for ID: %d",
                book_id
            )

        return jsonify(data), response.status_code

    except requests.exceptions.RequestException:
        app.logger.error(
            "Catalog service unavailable during info request for book ID: %d",
            book_id
        )
        return jsonify({
            "error": "Catalog service is unavailable"
        }), 503

    except ValueError:
        app.logger.error(
            "Invalid catalog response during info request for book ID: %d",
            book_id
        )
        return jsonify({
            "error": "Invalid response from catalog service"
        }), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
