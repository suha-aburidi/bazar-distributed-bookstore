
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "order")
)

with tempfile.TemporaryDirectory() as temp_dir:
    os.environ["ORDER_DB_PATH"] = str(
        Path(temp_dir) / "test_orders.db"
    )

    from database import (
        init_db,
        sync_order,
        get_order_by_id,
        get_orders
    )

    init_db()

    order = {
        "id": 1,
        "book_id": 5,
        "book_title": "How to finish Project 3 on time",
        "price": 45.0,
        "quantity": 1,
        "status": "success",
        "created_at": "2026-12-16T12:00:00"
    }

    first = sync_order(order)
    assert first == order
    print("Order replication: PASSED")

    second = sync_order(order)
    assert second == order
    assert len(get_orders()) == 1
    print("Duplicate prevention: PASSED")

    assert get_order_by_id(1) == order
    print("Order lookup: PASSED")

    conflicting_order = dict(order)
    conflicting_order["price"] = 99.0

    try:
        sync_order(conflicting_order)
    except ValueError:
        print("Conflict detection: PASSED")
    else:
        raise AssertionError("Conflict was not detected")

    assert get_order_by_id(1) == order

    print("All order database tests PASSED!")
