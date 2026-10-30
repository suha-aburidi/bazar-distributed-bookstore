# Order Service Documentation

## 1. Overview

The Order Service is a backend component of Bazar.com, a distributed online bookstore developed for the Distributed and Operating Systems (DOS) course.

It is responsible for processing book purchases, communicating with the Catalog Service, updating book stock, and storing successful purchases in an SQLite database.

The service is implemented using Python and Flask and runs in an independent Docker container.

## 2. Service Architecture

The purchase workflow follows this communication path:

```text
Client
   |
   v
Frontend Service (Port 5000)
   |
   v
Order Service (Port 5002)
   |
   +----> Catalog Service (Port 5001)
   |          |
   |          v
   |     Catalog SQLite Database
   |
   +----> Order SQLite Database
```

The services communicate through HTTP REST APIs and exchange JSON data.

The Order Service uses the Docker service name `catalog` to communicate with the Catalog Service.

## 3. Responsibilities

The Order Service performs the following operations:

- Receives purchase requests for individual books.
- Retrieves book information from the Catalog Service.
- Requests an atomic stock decrement.
- Rejects purchases for nonexistent or out-of-stock books.
- Stores successful purchases in SQLite.
- Provides an endpoint to retrieve purchase history.
- Logs successful purchases and errors.
- Attempts to restore stock if saving an order fails.

## 4. REST API Endpoints

### GET /health

Checks whether the Order Service is running.

Example request:

```bash
curl http://localhost:5002/health
```

Expected response:

```json
{
  "service": "order",
  "status": "running"
}
```

HTTP status: `200 OK`

### POST /purchase/`<book_id>`

Purchases one copy of a specified book.

Example request through the Frontend Service:

```bash
curl -i -X POST http://localhost:5000/purchase/1
```

Example successful response:

```json
{
  "message": "Purchase completed successfully",
  "order_id": 4,
  "book_id": 1,
  "title": "How to get a good grade in DOS in 40 minutes a day.",
  "price": 50.0,
  "quantity": 1,
  "status": "success"
}
```

The order ID and book price depend on the current database state.

Possible HTTP responses:

| Status | Description |
|---|---|
| 200 OK | Purchase completed successfully |
| 404 Not Found | Book does not exist |
| 409 Conflict | Book is out of stock |
| 500 Internal Server Error | Failed to save the order |
| 502 Bad Gateway | Invalid Catalog Service response |
| 503 Service Unavailable | Catalog Service communication failed |

### GET /orders

Retrieves all recorded purchases, ordered from newest to oldest.

Example request:

```bash
curl http://localhost:5002/orders
```

Response format:

```json
{
  "count": 1,
  "orders": [
    {
      "id": 1,
      "book_id": 2,
      "book_title": "RPCs for Noobs.",
      "price": 50.0,
      "quantity": 1,
      "status": "success",
      "created_at": "2026-10-30T12:21:00.870282"
    }
  ]
}
```

The example illustrates the response structure; actual results depend on stored orders.

## 5. Order Database

The Order Service uses SQLite to store purchase records.

The `orders` table contains:

| Column | Type | Description |
|---|---|---|
| id | INTEGER | Unique order identifier (primary key) |
| book_id | INTEGER | Purchased book identifier |
| book_title | TEXT | Book title at purchase time |
| price | REAL | Book price at purchase time |
| quantity | INTEGER | Number of purchased copies (currently 1) |
| status | TEXT | Purchase status |
| created_at | TEXT | Purchase timestamp |

The table is created automatically when the Order Service starts.

### Persistent Storage

The Docker Compose configuration mounts the named volume `order_data` at `/app/data`.

The database path is configured using:

```text
ORDER_DB_PATH=/app/data/orders.db
```

This ensures that order records survive container recreation, provided the Docker volume is preserved.

Do not use `docker compose down -v` unless persistent data deletion is intended.

## 6. Purchase Workflow

When a purchase request is received:

1. The Order Service requests book details from `GET /info/<book_id>` on the Catalog Service.
2. The Catalog Service returns the book information or a `404` error.
3. The Order Service requests a stock decrement using `PATCH /stock/<book_id>` with `{"delta": -1}`.
4. The Catalog Service atomically updates stock or rejects the request if insufficient stock is available.
5. After a successful stock update, the Order Service saves the purchase in SQLite.
6. The Order Service returns a success response containing the new order ID.

A successful purchase reduces available stock by one and creates one order record.

## 7. Concurrency Control

The Catalog Service performs stock updates using an atomic SQLite statement.

This prevents concurrent purchase requests from reducing stock below zero.

### Concurrent Purchase Test

The following scenario was tested:

- Initial stock: 2 copies.
- Concurrent purchase requests: 5.
- Successful purchases: 2.
- Rejected purchases: 3.
- Final stock: 0.

The test demonstrated that stock was not oversold during these concurrent requests.

The stock was restored after testing.

## 8. Reliability and Compensating Action

The purchase operation involves two independent databases: the Catalog database and the Order database.

A potential failure occurs when stock is successfully decremented but the Order Service fails to save the purchase.

To reduce this inconsistency, the Order Service implements a compensating action.

If SQLite raises an error while saving the order:

1. The error is logged.
2. The Order Service sends `PATCH /stock/<book_id>` with `{"delta": 1}` to the Catalog Service.
3. If restoration succeeds, the service logs the successful compensation.
4. If restoration fails, the service logs a critical error.
5. The purchase endpoint returns `500 Internal Server Error`.

This is a best-effort compensation mechanism, not a distributed database transaction. Network failures and ambiguous request outcomes can still cause inconsistencies, so a production system would require stronger recovery and reconciliation mechanisms.

## 9. Testing

The Order Service was tested using HTTP requests and Python's `unittest` framework.

### Functional Tests

| Test | Expected Result | Observed Result |
|---|---|---|
| Health check | HTTP 200 | Passed |
| Successful purchase | HTTP 200 and new order | Passed |
| Book not found | HTTP 404 | Passed |
| Out of stock | HTTP 409 | Passed |
| Order persistence after container recreation | Existing orders retained | Passed |
| Concurrent purchases | No negative stock or overselling | Passed |

### Reliability Unit Test

Test file:

```text
tests/test_order_reliability.py
```

The test uses `unittest.mock` to simulate Catalog Service responses and an SQLite failure.

It verifies that:

- The purchase endpoint returns HTTP 500 when saving fails.
- The stock decrement request is made with `{"delta": -1}`.
- The compensation request is made with `{"delta": 1}`.
- Saving the order was attempted.

The test does not modify the real Catalog database or production order records.

### Run the Reliability Test

From Windows Git Bash, in the project directory:

```bash
MSYS_NO_PATHCONV=1 docker compose run --rm --no-deps -v "$(pwd -W)/tests:/app/tests:ro" order python -m unittest discover -s /app/tests -p "test_order_reliability.py" -v
```

Observed test result:

```text
Ran 1 test in 0.117s

OK
```

## 10. Docker Commands

Start the complete system:

```bash
docker compose up -d --build
```

Rebuild only the Order Service:

```bash
docker compose up -d --build --no-deps order
```

View Order Service logs:

```bash
docker compose logs order
```

Check service status:

```bash
curl http://localhost:5002/health
```

Stop containers while preserving named volumes:

```bash
docker compose down
```

## 11. Logging

The Order Service records:

- Incoming purchase requests.
- Successful purchase operations.
- Out-of-stock rejections.
- Catalog communication failures.
- SQLite order-saving failures.
- Successful stock restoration.
- Failed compensation attempts.

Logs help diagnose failures across the distributed services.

## 12. Limitations and Future Improvements

Current limitations include:

- Purchases are limited to one book copy per request.
- The Order Service does not implement payment processing.
- Compensation is best-effort and cannot guarantee recovery from every failure.
- Purchase requests do not currently use idempotency keys.
- Additional automated integration and failure-recovery tests would improve coverage.

Possible future improvements include durable retry mechanisms, reconciliation between the Catalog and Order databases, and idempotent purchase processing.

## 13. Summary

The Order Service provides the purchasing functionality of Bazar.com through a Flask REST API and an SQLite database.

It integrates with the Catalog Service, maintains persistent order records, handles out-of-stock errors, and relies on atomic Catalog stock updates to prevent overselling.

The implementation also includes application logging, a best-effort compensation mechanism, and automated reliability testing.