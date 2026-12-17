import logging
import os
from itertools import cycle
from threading import Lock
from time import perf_counter
from urllib.parse import quote

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)
app.logger.setLevel(logging.INFO)
REQUEST_TIMEOUT = 5


class RoundRobin:
    def __init__(self, urls):
        self.urls = cycle(urls)
        self.lock = Lock()

    def select(self):
        with self.lock:
            return next(self.urls)


def replicas(name, default):
    raw = os.getenv(name + "_URLS") or os.getenv(name + "_URL", default)
    urls = [url.strip().rstrip("/") for url in raw.split(",") if url.strip()]
    if not urls:
        raise ValueError(f"No replicas configured for {name}")
    return RoundRobin(urls)


catalog = replicas("CATALOG", "http://catalog:5001")
order = replicas("ORDER", "http://order:5002")
CACHE_ENABLED = os.getenv("CACHE_ENABLED", "false").lower() in ("true", "1", "yes")
lock = Lock()
cache = {}
generation = {}
pending = {}
completed = set()


def valid_book(data, book_id):
    return (
        isinstance(data, dict) and "error" not in data
        and type(data.get("id")) is int and data["id"] == book_id
        and all(isinstance(data.get(k), str) and data[k].strip()
                for k in ("title", "topic"))
        and type(data.get("quantity")) is int and data["quantity"] >= 0
        and type(data.get("price")) in (float, int)
        and 0 <= data["price"] < float("inf")
    )


def forward(pool, path):
    url = pool.select() + path
    name = "Order" if pool is order else "Catalog"
    send = requests.post if pool is order else requests.get
    app.logger.info("Forwarding to %s", url)
    try:
        # Never replay a purchase through a redirect or automatic failover.
        response = send(url, timeout=REQUEST_TIMEOUT, allow_redirects=False)
        status = response.status_code
        if 300 <= status < 400:
            raise ValueError("Unexpected redirect")
        data = response.json()
        if status >= 400:
            app.logger.warning("%s returned %d", url, status)
        return data, status
    except ValueError as exc:
        app.logger.error("Invalid response from %s: %s", url, exc)
        return {"error": f"Invalid response from {name} service"}, 502
    except requests.Timeout:
        app.logger.error("Timeout contacting %s", url)
    except requests.RequestException as exc:
        app.logger.error("Connection failure %s: %s", url, exc)
    return {"error": f"{name} service is unavailable"}, 503


@app.before_request
def log_request():
    app.logger.info("%s %s", request.method, request.path)


@app.get("/health")
def health():
    response = jsonify(service="frontend", status="running")
    if os.getenv("LAB2_TEST") == "1":
        response.headers["X-Lab2-Test"] = "1"
    return response


@app.get("/search/<path:topic>")
def search_books(topic):
    data, status = forward(catalog, "/search/" + quote(topic))
    return jsonify(data), status


@app.post("/purchase/<int:book_id>")
def purchase_book(book_id):
    data, status = forward(order, f"/purchase/{book_id}")
    return jsonify(data), status


def busy():
    return jsonify(error="Book update in progress or read superseded"), 503, {
        "X-Cache": "BLOCKED", "Retry-After": "1"
    }


@app.get("/info/<int:book_id>")
def book_info(book_id):
    with lock:
        if pending.get(book_id):
            return busy()
        version = generation.get(book_id, 0)
        if CACHE_ENABLED and book_id in cache:
            app.logger.info("HIT %d", book_id)
            return jsonify(cache[book_id]), 200, {"X-Cache": "HIT"}

    # Never hold the cache lock during a network operation.
    mode = "MISS" if CACHE_ENABLED else "BYPASS"
    app.logger.info("%s %d", mode, book_id)
    data, status = forward(catalog, f"/info/{book_id}")
    with lock:
        # Even a completed update invalidates an earlier in-flight read.
        if version != generation.get(book_id, 0):
            return busy()
        if status == 200:
            if not valid_book(data, book_id):
                app.logger.error("Invalid book %d", book_id)
                return jsonify(error="Invalid catalog book"), 502, {"X-Cache": mode}
            if CACHE_ENABLED:
                cache[book_id] = data
    return jsonify(data), status, {"X-Cache": mode}


@app.post("/internal/cache/invalidate/<int:book_id>")
@app.post("/internal/cache/release/<int:book_id>")
def update_cache(book_id):
    start = perf_counter()
    body = request.get_json(silent=True)
    op = body.get("operation_id") if isinstance(body, dict) else None
    if not isinstance(op, str) or not op.strip() or len(op) > 128:
        return jsonify(error="Expected a nonempty operation_id up to 128 characters"), 400

    invalidate = "/invalidate/" in request.path
    key = (book_id, op)
    with lock:
        active = pending.get(book_id, set())
        if key in completed:
            pass  # Delayed duplicate, including invalidate after release.
        elif invalidate:
            if op not in active:
                active.add(op)
                pending[book_id] = active
                generation[book_id] = generation.get(book_id, 0) + 1
                cache.pop(book_id, None)
        elif op in active:
            active.remove(op)
            completed.add(key)
        else:
            return jsonify(error="Unknown operation"), 409
        count = len(active)
    elapsed = (perf_counter() - start) * 1000
    app.logger.info("%s operation=%r pending=%d", request.path, op, count)
    return jsonify(operation_id=op, pending=count, processing_ms=elapsed)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
