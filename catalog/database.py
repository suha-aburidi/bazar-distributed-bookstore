
import os
import sqlite3
from pathlib import Path

# Identify the current catalog replica
REPLICA_ID = os.getenv("REPLICA_ID", "1")

# Each replica has its own SQLite database
DATA_DIR = Path(__file__).resolve().parent / "data"
DB_PATH = DATA_DIR / f"catalog{REPLICA_ID}.db"


# Initial bookstore catalog

# Initial bookstore catalog
BOOKS = [
    (1, "How to get a good grade in DOS in 40 minutes a day.",
     "distributed systems", 10, 50.0),

    (2, "RPCs for Noobs.",
     "distributed systems", 10, 50.0),

    (3, "Xen and the Art of Surviving Undergraduate School.",
     "undergraduate school", 10, 40.0),

    (4, "Cooking for the Impatient Undergrad.",
     "undergraduate school", 10, 30.0),

    # New books added in Lab 2
    (5, "How to finish Project 3 on time",
     "distributed systems", 10, 45.0),

    (6, "Why theory classes are so hard.",
     "undergraduate school", 10, 35.0),

    (7, "Spring in the Pioneer Valley",
     "undergraduate school", 10, 25.0)
]


def get_connection():
    """Create a database connection with a timeout."""
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize the catalog database and insert default books."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                topic TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity >= 0),
                price REAL NOT NULL CHECK (price >= 0)
            )
        """)

        # Insert default books without overwriting existing records
        conn.executemany("""
            INSERT OR IGNORE INTO books
            (id, title, topic, quantity, price)
            VALUES (?, ?, ?, ?, ?)
        """, BOOKS)

        conn.commit()


def get_books_by_topic(topic):
    """Return books matching the specified topic."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title
            FROM books
            WHERE LOWER(topic) = LOWER(?)
            ORDER BY id
            """,
            (topic,)
        ).fetchall()

        return [dict(row) for row in rows]


def get_book_by_id(book_id):
    """Return a book's details by its ID."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, title, topic, quantity, price
            FROM books
            WHERE id = ?
            """,
            (book_id,)
        ).fetchone()

        return dict(row) if row else None


def update_book_price(book_id, new_price):
    """Update a book's price."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE books
            SET price = ?
            WHERE id = ?
            """,
            (new_price, book_id)
        )

        if cursor.rowcount == 0:
            return None

        row = conn.execute(
            "SELECT id, title, topic, quantity, price FROM books WHERE id = ?",
            (book_id,)
        ).fetchone()

        conn.commit()
        return dict(row)


def update_book_stock(book_id, delta):
    """Atomically change stock without allowing negative quantities."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE books
            SET quantity = quantity + ?
            WHERE id = ?
              AND quantity + ? >= 0
            """,
            (delta, book_id, delta)
        )

        if cursor.rowcount == 0:
            book = conn.execute(
                "SELECT id FROM books WHERE id = ?",
                (book_id,)
            ).fetchone()

            if book is None:
                return None, "not_found"

            return None, "insufficient_stock"

        row = conn.execute(
            "SELECT id, title, topic, quantity, price FROM books WHERE id = ?",
            (book_id,)
        ).fetchone()

        conn.commit()
        return dict(row), None

  
def sync_book(book_id, price, quantity):
    """Apply the primary replica's book state locally."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE books
            SET price = ?, quantity = ?
            WHERE id = ?
            """,
            (price, quantity, book_id)
        )

        if cursor.rowcount == 0:
            return None

        conn.commit()

    return get_book_by_id(book_id)


if __name__ == "__main__":
    init_db()
    print("Catalog database initialized successfully!")
