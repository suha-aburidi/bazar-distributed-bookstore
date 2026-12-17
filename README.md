# Bazar.com - Distributed Online Bookstore

Bazar.com is a Python bookstore for the Distributed Operating Systems (DOS) course. The command-line client lets users search by topic, check prices and stock, and purchase one copy of a book at a time.

Lab 1 runs a single instance of each service. The Lab 2 frontend supports round-robin routing and in-memory caching. The backend on this branch uses the Lab 1 storage model, so the five-service configuration currently has independent, unsynchronized databases.

## Run Lab 1

The CLI requires Python 3 and Requests. Docker Desktop runs the services through Docker Compose. The following PowerShell commands use the repository root as the working directory.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install requests
docker compose up -d --build
docker compose ps
.\.venv\Scripts\python.exe client.py
```

The CLI supports topic search (1), book details (2), purchase (3) and exit (4). A successful purchase creates an order and reduces the quantity by one.

### Service logs and shutdown

```powershell
docker compose logs frontend catalog order
docker compose down
```

## How a request moves through the system

The Flask services exchange JSON over HTTP REST APIs. Docker Compose runs each service in its own container.

| Service | Lab 1 host port | Responsibility |
| --- | --- | --- |
| Frontend | 5000 | Receives client requests and routes them to Catalog or Order. |
| Catalog | 5001 | Searches books and manages prices and stock in SQLite. |
| Order | 5002 | Requests stock changes from Catalog and stores purchases in a separate SQLite database. |

Catalog uses a conditional SQL update to prevent stock from falling below zero. If Order fails to save a purchase after the decrement, it attempts to restore the stock. Both databases use persistent Docker volumes.

### Initial Lab 1 catalog

| ID | Book title | Topic |
| --- | --- | --- |
| 1 | How to get a good grade in DOS in 40 minutes a day. | distributed systems |
| 2 | RPCs for Noobs. | distributed systems |
| 3 | Xen and the Art of Surviving Undergraduate School. | undergraduate school |
| 4 | Cooking for the Impatient Undergrad. | undergraduate school |

## REST API

| Service | Method | Endpoint | Purpose |
| --- | --- | --- | --- |
| All | GET | `/health` | Check service status. |
| Frontend, Catalog | GET | `/search/<topic>` | List matching IDs and titles. |
| Frontend, Catalog | GET | `/info/<book_id>` | Return title, topic, price and quantity. |
| Frontend, Order | POST | `/purchase/<book_id>` | Buy one copy. A missing book returns 404 and insufficient stock returns 409. |
| Catalog | PATCH | `/price/<book_id>` | Set the price with a body such as `{"price":50}`. |
| Catalog | PATCH | `/stock/<book_id>` | Adjust stock by a signed integer such as `{"delta":5}`. |
| Order | GET | `/orders` | List saved purchases, newest first. |

### Lab 1 request examples

```powershell
curl.exe "http://localhost:5000/search/distributed%20systems"
curl.exe -i http://localhost:5000/info/1
curl.exe http://localhost:5002/orders
```

## Lab 2 - Replication, caching and consistency

[compose.lab2.yaml](compose.lab2.yaml) defines one frontend and two instances of each backend service. Each backend instance has its own SQLite volume. The two Compose configurations share host ports 5000–5002.

| Container | Host port | Internal URL |
| --- | --- | --- |
| frontend | 5000 | `http://frontend:5000` |
| catalog1 | 5001 | `http://catalog1:5001` |
| catalog2 | 5003 | `http://catalog2:5001` |
| order1 | 5002 | `http://order1:5002` |
| order2 | 5004 | `http://order2:5002` |

### Frontend behavior

The frontend uses separate thread-safe round-robin counters for Catalog and Order. Searches and uncached lookups rotate through `CATALOG_URLS`. Purchases rotate through `ORDER_URLS` and are never retried automatically.

The frontend caches validated, successful book lookups in memory. Lab 1 defaults to caching off and Lab 2 defaults to caching on. The `X-Cache` response header on `/info/<book_id>` shows how the request was handled.

| X-Cache | Meaning |
| --- | --- |
| `HIT` | The frontend served a cached book without advancing the Catalog counter. |
| `MISS` | The frontend requested the book from Catalog and caches a valid success response. |
| `BYPASS` | Caching is disabled. The frontend forwards the lookup to Catalog. |
| `BLOCKED` | An update is pending or superseded this read. The frontend returns HTTP 503 with `Retry-After: 1`. |

### Backend integration

Before changing a book's stock or price, the Catalog coordinator must call `POST /internal/cache/invalidate/<book_id>` and wait for HTTP 200 with the matching `operation_id`. After both replicas agree, it must call `POST /internal/cache/release/<book_id>` with the same identifier. Each new write uses a unique identifier.

The frontend tracks pending writes and a version counter per book. A read that started before invalidation cannot repopulate the cache with stale data.

### Verification and performance

This command validates the five-service Compose configuration.

```powershell
docker compose -p bazar-lab2 -f compose.lab2.yaml config --quiet
```

The experiments require synchronized replicas, Catalog cache notifications and an isolated database for each service instance. Each run creates orders and changes stock and prices.

- [benchmark_lab2.py](benchmark_lab2.py) checks cache invalidation after a purchase, a restock and a price change. It also measures query and purchase times with caching off and on.
- [plot_lab2.py](plot_lab2.py) turns completed, matching runs into a summary table and four graphs.

## Documentation

- [Lab 1 report](docs/Bazar_report.pdf), [CLI output](docs/client-output.txt) and [Order service documentation](docs/order-service.md)
