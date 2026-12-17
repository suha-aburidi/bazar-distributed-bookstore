
import requests
from concurrent.futures import ThreadPoolExecutor

CATALOG_1 = "http://127.0.0.1:5001"
CATALOG_2 = "http://127.0.0.1:5003"
BOOK_ID = 5


def get_book(server):
    response = requests.get(
        f"{server}/info/{BOOK_ID}",
        timeout=20
    )
    response.raise_for_status()
    return response.json()


def decrease_stock(index):
    # Alternate requests between the two replicas.
    server = CATALOG_1 if index % 2 == 0 else CATALOG_2

    response = requests.patch(
        f"{server}/stock/{BOOK_ID}",
        json={"delta": -1},
        timeout=20
    )

    return response.status_code


def main():
    before_1 = get_book(CATALOG_1)
    before_2 = get_book(CATALOG_2)

    assert before_1 == before_2, "Initial replicas differ"
    assert before_1["quantity"] == 10, "Expected 10 books"

    print("Initial stock:", before_1["quantity"])

    # Send 15 concurrent requests for only 10 books.
    with ThreadPoolExecutor(max_workers=15) as executor:
        results = list(
            executor.map(decrease_stock, range(15))
        )

    successful = results.count(200)
    rejected = results.count(409)

    book_1 = get_book(CATALOG_1)
    book_2 = get_book(CATALOG_2)

    print("Total requests:", len(results))
    print("Successful requests:", successful)
    print("Rejected requests:", rejected)
    print("Replica 1 stock:", book_1["quantity"])
    print("Replica 2 stock:", book_2["quantity"])
    print("Replicas identical:", book_1 == book_2)

    assert successful == 10
    assert rejected == 5
    assert book_1["quantity"] == 0
    assert book_1 == book_2

    print("Concurrency test PASSED!")


if __name__ == "__main__":
    main()
