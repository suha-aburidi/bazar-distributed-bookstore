# Bazar.com — Distributed Online Bookstore

Bazar.com is a Distributed Operating Systems course project. The Python CLI searches by topic, displays book details and buys one copy at a time. **Lab 2** extends Lab 1 with two replicas per backend, round-robin routing and a coherent in-memory book cache. The Flask services exchange JSON over HTTP REST APIs and store books and orders in SQLite.

## Run Lab 2

Use Docker Desktop with Docker Compose v2 or later, Python 3 and PowerShell. Run the commands from the repository root. Free ports 5000–5004 first. Lab 1 shares ports 5000–5002.

```powershell
docker compose -p bazar-lab2 -f compose.lab2.yaml up -d --build
docker compose -p bazar-lab2 -f compose.lab2.yaml ps
5000..5004 | ForEach-Object { curl.exe -fsS "http://localhost:$_/health" }
```

Wait until all five services report `running`. The frontend is at `http://localhost:5000`. To use the CLI, create a virtual environment once, install Requests and start the client.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install requests
.\.venv\Scripts\python.exe client.py
```

Choose 1 to search, 2 for details, 3 to purchase or 4 to exit. The following HTTP examples are read-only. Repeat the information request to check the `X-Cache` header.

```powershell
curl.exe "http://localhost:5000/search/distributed%20systems"
curl.exe -i http://localhost:5000/info/1
curl.exe http://localhost:5002/orders
```

## Architecture and persistence

| Service | Host port | Compose URL | Role |
|---|---:|---|---|
| frontend | 5000 | `http://frontend:5000` | Client entry point, routing and cache |
| catalog1 | 5001 | `http://catalog1:5001` | Catalog primary |
| catalog2 | 5003 | `http://catalog2:5001` | Catalog backup |
| order1 | 5002 | `http://order1:5002` | Order primary |
| order2 | 5004 | `http://order2:5002` | Order backup |

**Routing.** The frontend uses separate thread-safe Round Robin selectors for `CATALOG_URLS` and `ORDER_URLS`. Searches and uncached lookups rotate across Catalog replicas. Every purchase goes to the next Order replica. A backup forwards writes to its primary.

**Replication.** Each primary serializes writes, checks backup availability and verifies the record returned by its backup after synchronization. Catalog uses a conditional SQL update to prevent negative stock. Order attempts to restore one copy if its local insert fails. These steps do not form a distributed transaction. Check stock and order history before retrying a timed-out purchase. There is no automatic failover.

**Storage.** Each backend has its own SQLite database in a named Docker volume mounted at `/app/data`. Volumes survive container replacement. The frontend cache and pending operation IDs reside in memory.

## Cache consistency

Only validated, successful `GET /info/<book_id>` responses are cached. Lab 2 enables caching by default. Set `$env:CACHE_ENABLED="false"` or `$env:CACHE_ENABLED="true"` in PowerShell and repeat the startup command to apply the setting. Catalog sends notifications in both modes.

| X-Cache | Meaning |
|---|---|
| HIT | Return the cached book without advancing the Catalog selector. |
| MISS | Fetch the book from Catalog and cache a valid, current response. |
| BYPASS | Forward the lookup with caching disabled. |
| BLOCKED | A pending update or obsolete read triggered HTTP 503 with `Retry-After: 1`. |

Before a stock or price change, Catalog sends a unique `operation_id` to the frontend and waits for acknowledgement. Invalidation evicts the book and advances its generation so an older in-flight read cannot refill the cache. After synchronization, Catalog releases that ID. Reads resume when all pending IDs for the book have cleared.

## REST API

| Service | Method and path | Purpose |
|---|---|---|
| All | `GET /health` | Check service status. |
| Frontend, Catalog | `GET /search/<topic>` | List matching IDs and titles. |
| Frontend, Catalog | `GET /info/<book_id>` | Read ID, title, topic, price and quantity. |
| Frontend, Order | `POST /purchase/<book_id>` | Buy one copy. Missing books return 404 and insufficient stock returns 409. |
| Catalog | `PATCH /stock/<book_id>` | Apply a signed delta such as `{"delta":5}`. |
| Catalog | `PATCH /price/<book_id>` | Set a price such as `{"price":60.0}`. |
| Order | `GET /orders` | List saved orders. |

Internal endpoints include `POST /internal/cache/invalidate/<book_id>` and `POST /internal/cache/release/<book_id>` on Frontend, `PUT /internal/sync/<book_id>` on Catalog and `PUT /internal/sync/order` on Order.

## Book catalog

| ID | Title | Topic |
|---:|---|---|
| 1 | How to get a good grade in DOS in 40 minutes a day. | distributed systems |
| 2 | RPCs for Noobs. | distributed systems |
| 3 | Xen and the Art of Surviving Undergraduate School. | undergraduate school |
| 4 | Cooking for the Impatient Undergrad. | undergraduate school |
| 5 | How to finish Project 3 on time | distributed systems |
| 6 | Why theory classes are so hard. | undergraduate school |
| 7 | Spring in the Pioneer Valley | undergraduate school |

## Performance evaluation

Three paired runs on one Docker host measured sequential requests for the same book. Each configuration contributed 300 samples per operation after warm-up.

| Operation | Cache OFF | Cache ON |
|---|---:|---:|
| Query | 14.613 ms | 10.151 ms |
| Purchase | 60.306 ms | 59.573 ms |

Caching reduced mean query response time by **30.53%**. Purchases showed no consistent benefit across pairs. The first read after a purchase averaged 14.158 ms with caching enabled.

## Project structure and documentation

- `frontend/`, `catalog/` and `order/` contain the Flask applications, dependencies and Dockerfiles. `client.py` provides the CLI.
- [Lab 2 Compose](compose.lab2.yaml) defines the five-service deployment. [Lab 1 Compose](compose.yaml) retains the original three-service layout. With the current backend, Lab 1 permits reads but purchases, stock changes and price changes return HTTP 503 because backups are absent.
- [Benchmark](benchmark_lab2.py) runs consistency checks or timing trials. It changes stock and creates orders. Use isolated test data only. [Plotting script](plot_lab2.py) processes one pair of runs. The published analysis aggregates three pairs and uses Catalog logs for notification timings.
- **Lab 2** — [Design report](docs/lab2/Bazar_Lab2_Report.pdf) · [Execution output](docs/lab2/lab2-output.txt) · [Performance results and graphs](docs/lab2/performance-results.md)
- **Lab 1 archive** — [Design report](docs/Bazar_report.pdf) · [Client output](docs/client-output.txt) · [Order service documentation](docs/order-service.md)

## Logs and safe shutdown

Inspect service logs as needed. The stop command preserves all four database volumes.

```powershell
docker compose -p bazar-lab2 -f compose.lab2.yaml logs --tail 50
docker compose -p bazar-lab2 -f compose.lab2.yaml stop
```
