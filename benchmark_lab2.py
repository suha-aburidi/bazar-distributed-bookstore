"""Sequential Lab 2 experiments against a disposable Compose project only."""
import argparse
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import requests

from frontend.app import valid_book

FRONT = "http://127.0.0.1:5000"
CAT = "http://127.0.0.1:5001"


def check(condition, message):
    if not condition:
        raise ValueError(message)


class Experiment:
    def __init__(self, args):
        self.args = args
        self.book = args.book
        self.enabled = args.mode != "off"
        self.rows = []
        self.phase = "setup"

    def call(self, label, method, url, validate, payload=None):
        row = dict(phase=self.phase, metric=label, ok=False)
        self.rows.append(row)
        start = perf_counter()
        try:
            r = requests.request(method, url, json=payload, timeout=15, allow_redirects=False)
            row.update(ms=(perf_counter()-start)*1000, status=r.status_code,
                       cache=r.headers.get("X-Cache"))
            data = r.json()
            row["response"] = data
            check(r.status_code == 200 and isinstance(data, dict), "Unexpected response")
            validate(data, r.headers)
            row["ok"] = True
            return data
        except (ValueError, requests.RequestException) as exc:
            row["error"] = str(exc)
            raise

    def read(self, label, mode, expected=None):
        def validate(data, headers):
            check(headers.get("X-Cache") == mode, f"Expected {mode}")
            check(valid_book(data, self.book), "Invalid book")
            check(expected is None or data == expected, "Unexpected book state")

        return self.call(label, "GET", f"{FRONT}/info/{self.book}", validate)

    def buy(self, book):
        def validate(data, headers):
            check(data.get("status") == "success" and data.get("book_id") == self.book
                  and type(data.get("order_id")) is int and data.get("quantity") == 1
                  and data.get("title") == book["title"] and data.get("price") == book["price"],
                  "Invalid purchase")

        self.call("purchase", "POST", f"{FRONT}/purchase/{self.book}", validate)
        return dict(book, quantity=book["quantity"]-1)

    def update(self, book, field, amount):
        stock = field == "quantity"
        path = "stock" if stock else "price"
        expected = dict(book, **{field: book[field]+amount})
        payload = {"delta": amount} if stock else {"price": expected[field]}
        self.call(path, "PATCH", f"{CAT}/{path}/{self.book}",
                  lambda d, h: check(d.get("book") == expected, "Incorrect update"), payload)
        return expected

    def notify(self, action, op):
        def validate(data, headers):
            t = data.get("processing_ms")
            check(data.get("operation_id") == op and data.get("pending") == int(action == "invalidate")
                  and type(t) in (int, float) and 0 <= t < float("inf"), "Invalid acknowledgement")

        self.call(action, "POST", f"{FRONT}/internal/cache/{action}/{self.book}",
                  validate, {"operation_id": op})

    def run(self):
        self.call("health", "GET", FRONT+"/health",
                  lambda d, h: check(h.get("X-Lab2-Test") == "1" and d.get("service") == "frontend",
                                     "Start an isolated LAB2_TEST=1 project"))
        hit = "HIT" if self.enabled else "BYPASS"
        miss = "MISS" if self.enabled else "BYPASS"
        book = self.read("initial", miss)
        target = self.args.count + self.args.warmup + 10
        if book["quantity"] < target:
            book = self.update(book, "quantity", target-book["quantity"])
            self.read("restocked", miss, book)
        self.read("ready", hit, book)

        if self.args.mode == "abc":
            for phase in "ABC":
                self.phase = phase
                self.read("before", hit, book)
                if phase == "A":
                    book = self.buy(book)
                else:
                    field = "quantity" if phase == "B" else "price"
                    book = self.update(book, field, 1)
                self.read("post_write", miss, book)
                self.read("verified", hit, book)
            return

        for self.phase, n in (("warmup", self.args.warmup), ("sample", self.args.count)):
            for _ in range(n):
                self.read("query", hit, book)
            for _ in range(n):
                book = self.buy(book)
                self.read("after_purchase", miss, book)
            if self.enabled:
                # Separate protocol probe without a DB write. No other writers allowed.
                for _ in range(n):
                    op = uuid4().hex
                    self.notify("invalidate", op)
                    self.notify("release", op)
                    self.read("post_release", miss, book)
                    self.read("hit", hit, book)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["off", "on", "abc"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--book", type=int, default=1)
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--isolated", required=True, action="store_true",
                        help="Confirm all five local ports belong to disposable test services")
    args = parser.parse_args()
    if min(args.book, args.count, args.warmup) < 1:
        parser.error("Use positive integers")
    run = Experiment(args)
    result = dict(mode=args.mode, count=args.count, warmup=args.warmup,
                  book=args.book, complete=False, rows=run.rows)
    with args.output.open("x", encoding="utf8") as file:
        try:
            run.run()
            result["complete"] = True
        finally:
            json.dump(result, file, indent=2, allow_nan=False)
            print(args.output, "complete =", result["complete"])


if __name__ == "__main__":
    main()
