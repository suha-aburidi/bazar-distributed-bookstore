
import sqlite3
from pathlib import Path

# Store the database in the catalog service data directory
DATA_DIR = Path(__file__).resolve().parent / "data"
DB_PATH = DATA_DIR / "catalog.db"

# Initial bookstore catalog
BOOKS = [
    (1, "How to get a good grade in DOS in 40 minutes a day.",
     "distributed systems", 10, 50.0),

    (2, "RPCs for Noobs.",
     "distributed systems", 10, 50.0),

    (3, "Xen and the Art of Surviving Undergraduate School.",
     "undergraduate school", 10, 40.0),

    (4, "Cooking for the Impatient Undergrad.",
     "undergraduate school", 10, 30.0)
]


def init_db():
    """Initialize the catalog database and insert default books."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:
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
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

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
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        row = conn.execute(
            """
            SELECT id, title, topic, quantity, price
            FROM books
            WHERE id = ?
            """,
            (book_id,)
        ).fetchone()

        return dict(row) if row else None


if __name__ == "__main__":
    init_db()
    print("Catalog database initialized successfully!")
