
import sqlite3
import os
from datetime import datetime
from contextlib import contextmanager

# Store the SQLite database inside the order service directory.

REPLICA_ID = os.getenv("REPLICA_ID", "1")

DB_PATH = os.environ.get(
    "ORDER_DB_PATH",
    os.path.join(
        os.path.dirname(__file__),
        f"orders{REPLICA_ID}.db"
    )
)




@contextmanager
def get_connection():
    """Create and safely close a database connection."""

    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def init_db():
    """Create the orders table if it does not already exist."""

    # Ensure that the database directory exists.
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)

    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                book_title TEXT NOT NULL,
                price REAL NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


def save_order(book_id, book_title, price, status="success"):
    """Save a completed purchase in the database."""

    # Each purchase represents one copy of a book.
    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO orders
            (book_id, book_title, price, quantity, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            book_id,
            book_title,
            price,
            1,
            status,
            datetime.now().isoformat()
        ))

        return cursor.lastrowid


def get_orders():
    """Return all saved orders, newest first."""

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT * FROM orders
            ORDER BY id DESC
        """).fetchall()

        return [dict(row) for row in rows]


def get_order_by_id(order_id):
    """Return a single order by its ID."""

    with get_connection() as connection:
        row = connection.execute("""
            SELECT * FROM orders
            WHERE id = ?
        """, (order_id,)).fetchone()

        return dict(row) if row else None


def sync_order(order):
    """Replicate an existing order without creating a new purchase."""

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO orders
            (id, book_id, book_title, price,
             quantity, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING
        """, (
            order["id"],
            order["book_id"],
            order["book_title"],
            order["price"],
            order["quantity"],
            order["status"],
            order["created_at"]
        ))

        row = connection.execute("""
            SELECT * FROM orders
            WHERE id = ?
        """, (order["id"],)).fetchone()

        saved_order = dict(row)

        if saved_order != order:
            raise ValueError("Conflicting order data")

        return saved_order
