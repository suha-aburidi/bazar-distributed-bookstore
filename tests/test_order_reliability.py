
import os
import sys
import sqlite3
import unittest
from unittest.mock import patch, Mock

# Allow importing the Order Service from the order directory.
PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..")
)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "order"))

# Use a temporary database for tests, not the real orders database.
import tempfile

test_dir = tempfile.TemporaryDirectory()
os.environ["ORDER_DB_PATH"] = os.path.join(
    test_dir.name,
    "test_orders.db"
)

import app as order_app


class TestOrderReliability(unittest.TestCase):

    @patch.object(order_app, "save_order")
    @patch.object(order_app.requests, "patch")
    @patch.object(order_app.requests, "get")
    def test_stock_restored_when_database_fails(
        self, mock_get, mock_patch, mock_save_order
    ):
        """Restore stock if saving an order fails."""

        # Mock the catalog book information.
        mock_get.return_value = Mock(
            status_code=200,
            json=Mock(return_value={
                "id": 4,
                "title": "Cooking for the Impatient Undergrad.",
                "price": 30.0,
                "quantity": 10
            })
        )

        # Mock both stock updates as successful.
        mock_patch.return_value = Mock(status_code=200)

        # Simulate an SQLite failure.
        mock_save_order.side_effect = sqlite3.OperationalError(
            "Simulated database failure"
        )

        # Send a purchase request to the Flask application.
        client = order_app.app.test_client()
        response = client.post("/purchase/4")

        # The purchase must fail because the database failed.
        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.get_json()["error"],
            "Failed to save order"
        )

        # First call decrements stock; second restores it.
        self.assertEqual(mock_patch.call_count, 2)

        self.assertEqual(
            mock_patch.call_args_list[0].kwargs["json"],
            {"delta": -1}
        )

        self.assertEqual(
            mock_patch.call_args_list[1].kwargs["json"],
            {"delta": 1}
        )

        # Verify that saving the order was attempted.
        mock_save_order.assert_called_once()


if __name__ == "__main__":
    unittest.main()
