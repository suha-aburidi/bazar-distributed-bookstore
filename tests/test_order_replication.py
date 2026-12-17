
import requests
from concurrent.futures import ThreadPoolExecutor

BOOK_ID = 5

CATALOG_1 = "http://localhost:5001"
CATALOG_2 = "http://localhost:5003"

ORDER_1 = "http://localhost:5002"
ORDER_2 = "http://localhost:5004"


def get_book(url):
    response = requests.get(
        f"{url}/info/{BOOK_ID}",
        timeout=5
    )
    response.raise_for_status()
    return response.json()


def get_orders(url):
    response = requests.get(
        f"{url}/orders",
        timeout=5
    )
    response.raise_for_status()
    return response.json()["orders"]


def purchase(index):
    url = ORDER_1 if index % 2 == 0 else ORDER_2

    response = requests.post(
        f"{url}/purchase/{BOOK_ID}",
        timeout=90
    )

    return response.status_code


initial_book = get_book(CATALOG_1)
initial_stock = initial_book["quantity"]

initial_orders = get_orders(ORDER_1)

assert initial_book == get_book(CATALOG_2)
assert initial_orders == get_orders(ORDER_2)
assert initial_stock == 8

total_requests = initial_stock + 4

print("Initial stock:", initial_stock)
print("Initial orders:", len(initial_orders))
print("Total purchase requests:", total_requests)

with ThreadPoolExecutor(max_workers=total_requests) as executor:
    results = list(
        executor.map(purchase, range(total_requests))
    )

successful = results.count(200)
rejected = results.count(409)

unexpected = [
    code for code in results
    if code not in (200, 409)
]

book1 = get_book(CATALOG_1)
book2 = get_book(CATALOG_2)

orders1 = get_orders(ORDER_1)
orders2 = get_orders(ORDER_2)

print("Successful purchases:", successful)
print("Rejected purchases:", rejected)
print("Unexpected responses:", unexpected)

print("Catalog 1 stock:", book1["quantity"])
print("Catalog 2 stock:", book2["quantity"])

print("Order 1 count:", len(orders1))
print("Order 2 count:", len(orders2))

print("Catalog replicas identical:", book1 == book2)
print("Order replicas identical:", orders1 == orders2)

assert not unexpected
assert successful == initial_stock
assert rejected == 4

assert book1["quantity"] == 0
assert book2["quantity"] == 0

assert book1 == book2
assert orders1 == orders2

assert len(orders1) == len(initial_orders) + successful

order_ids = [order["id"] for order in orders1]

assert len(order_ids) == len(set(order_ids))

assert all(
    order["book_title"] == initial_book["title"]
    for order in orders1
    if order["book_id"] == BOOK_ID
)

print("Order concurrency test PASSED!")
