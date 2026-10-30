
# Bazar.com - Distributed Online Bookstore

## Project Overview

Bazar.com is a multi-tier online bookstore developed for the Distributed and Operating Systems (DOS) course.

The system uses a microservices architecture with three services:

- **Frontend Service:** Receives client requests and communicates with backend services.
- **Catalog Service:** Manages book information, prices, and stock quantities.
- **Order Service:** Handles book purchases and order records.

Services communicate using HTTP REST APIs and exchange JSON data.

## System Architecture

```text
Python CLI Client
        |
        v
Frontend Service (Port 5000)
        |
        +----> Catalog Service (Port 5001)
        |             |
        |             v
        |         SQLite Database
        |
        +----> Order Service (Port 5002)
                      |
                      v
                 Catalog Service
```

Each service runs in a separate Docker container using Docker Compose.

## Technologies

- Python
- Flask
- SQLite
- REST APIs
- Docker and Docker Compose
- Git and GitHub

## Book Catalog

The bookstore contains four books divided into two topics:

| ID | Book Title | Topic |
|----|------------|-------|
| 1 | How to get a good grade in DOS in 40 minutes a day. | distributed systems |
| 2 | RPCs for Noobs. | distributed systems |
| 3 | Xen and the Art of Surviving Undergraduate School. | undergraduate school |
| 4 | Cooking for the Impatient Undergrad. | undergraduate school |


## Project Structure

```text
Bazar-DOS/
|-- catalog/
|   |-- app.py
|   |-- database.py
|   |-- Dockerfile
|   `-- requirements.txt
|-- frontend/
|   |-- app.py
|   |-- Dockerfile
|   `-- requirements.txt
|-- order/
|-- docs/
|   `-- client-output.txt
|-- client.py
|-- compose.yaml
`-- README.md
```


## How to Run

### 1. Prerequisites

Install:

- Python 3
- Docker Desktop with Docker Compose

### 2. Start the Microservices

Open a terminal in the project directory and run:

```bash
docker compose up -d --build
```

### 3. Install Client Dependencies

```bash
pip install requests
```

### 4. Run the CLI Client

```bash
python client.py
```

The client provides an interactive menu for searching books and viewing book information.

### 5. View Service Logs

```bash
docker compose logs frontend catalog
```

### 6. Stop the Services

```bash
docker compose down
```

Do not use `docker compose down -v` unless you intend to delete persistent Docker volume data.

## Implemented REST APIs

### Frontend Service

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Check service status |
| GET | `/search/<topic>` | Search books by topic |
| GET | `/info/<book_id>` | Retrieve book information |

### Catalog Service

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Check service status |
| GET | `/search/<topic>` | Search books by topic |
| GET | `/info/<book_id>` | Retrieve book information |
| PATCH | `/price/<book_id>` | Update a book's price |
| PATCH | `/stock/<book_id>` | Atomically update book stock |

## Example Requests

Search for books:

```bash
curl "http://localhost:5000/search/distributed%20systems"
```

Get book information:

```bash
curl "http://localhost:5000/info/1"
```

Update book price:

```bash
curl -X PATCH "http://localhost:5001/price/1" -H "Content-Type: application/json" -d '{"price":50}'
```

Update book stock:

```bash
curl -X PATCH "http://localhost:5001/stock/1" -H "Content-Type: application/json" -d '{"delta":-1}'
```

## Persistence and Concurrency

The Catalog Service uses SQLite to store book information persistently.

A Docker named volume preserves catalog data when containers are recreated.

Stock updates use an atomic SQL statement to prevent negative stock quantities when concurrent requests occur.

## Logging

The Frontend and Catalog services record application-level logs for incoming requests, successful operations, and errors.

Docker Compose can be used to inspect service logs.

## Current Development Status

Completed:

- Catalog database initialization
- Book search and information retrieval
- Book price and stock updates
- Atomic stock updates and concurrency testing
- Persistent catalog storage
- Frontend integration with the Catalog Service
- Python CLI Client for search and information requests
- Frontend and Catalog application logging
- Client execution output documentation


## Course

Distributed and Operating Systems (DOS)

Project: Lab 1 - Bazar.com
```
