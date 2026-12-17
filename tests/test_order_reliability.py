import os
import sys
import sqlite3
import tempfile
import unittest
from unittest.mock import patch, Mock

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..")
)

sys.path.insert(
    0, os.path.join(PROJECT_ROOT, "order")
)

# Use an isolated database for testing.
test_dir = tempfile.TemporaryDirectory()

os.environ["ORDER_DB_PATH"] = os.path.join(
    test_dir.name,
    "test_orders.db"
)

os.environ["REPLICA_ID"] = "1"

import app as order_app


class TestOrderReliability(unittest.TestCase):

    @patch.object(order_app, "backup_is_available")
    @patch.object(order_app, "save_order")
    @patch.object(order_app.requests, "patch")
    @patch.object(order_app.requests, "get")
    def test_stock_restored_when_database_fails(
        self,
        mock_get,
        mock_patch,
        mock_save_order,
        mock_backup
    ):
        """Restore stock if saving an order fails."""

        mock_backup.return_value = True

        book = {
            "id": 4,
            "title": "Cooking for the Impatient Undergrad.",
            "price": 30.0,
            "quantity": 10
        }

        mock_get.return_value = Mock(
            status_code=200,
            json=Mock(return_value=book)
        )

        # Successful stock decrement.
        updated_book = dict(book)
        updated_book["quantity"] = 9

        decrement_response = Mock(
            status_code=200,
            json=Mock(return_value={
                "message": "Stock updated successfully",
                "book": updated_book
            })
        )

        # Successful stock restoration.
        restore_response = Mock(
            status_code=200,
            json=Mock(return_value={
                "message": "Stock updated successfully",
                "book": book
            })
        )

        mock_patch.side_effect = [
            decrement_response,
            restore_response
        ]

        # Simulate an SQLite failure.
        mock_save_order.side_effect = (
            sqlite3.OperationalError(
                "Simulated database failure"
            )
        )

        client = order_app.app.test_client()

        response = client.post("/purchase/4")

        self.assertEqual(response.status_code, 500)

        self.assertEqual(
            response.get_json()["error"],
            "Failed to save order"
        )

        self.assertEqual(mock_patch.call_count, 2)

        self.assertEqual(
            mock_patch.call_args_list[0].kwargs["json"],
            {"delta": -1}
        )

        self.assertEqual(
            mock_patch.call_args_list[1].kwargs["json"],
            {"delta": 1}
        )

        mock_save_order.assert_called_once()
        mock_backup.assert_called_once()

        self.assertEqual(order_app.get_orders(), [])

        print("\nStock decrement verified")
        print("Database failure simulated")
        print("Stock compensation verified")
        print("No failed order saved")
        print("Order reliability test PASSED!")


if __name__ == "__main__":
    unittest.main()