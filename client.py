
import requests

FRONTEND_URL = "http://localhost:5000"
REQUEST_TIMEOUT = 5


def search_books(topic):
    """Search for books and display matching results."""
    try:
        response = requests.get(
            f"{FRONTEND_URL}/search/{topic}",
            timeout=REQUEST_TIMEOUT
        )
        response.raise_for_status()
        data = response.json()

        print(f"\nSearch results for: {topic}")
        print("-" * 55)

        books = data.get("books", [])

        if not books:
            print("No books found.")
            return

        for book in books:
            print(f"Item number: {book['id']}")
            print(f"Title: {book['title']}")
            print("-" * 55)

    except requests.exceptions.RequestException as error:
        print(f"Search failed: {error}")
    except (ValueError, KeyError, TypeError) as error:
        print(f"Invalid search response: {error}")


def book_info(book_id):
    """Retrieve and display detailed book information."""
    try:
        response = requests.get(
            f"{FRONTEND_URL}/info/{book_id}",
            timeout=REQUEST_TIMEOUT
        )

        if response.status_code == 404:
            print(f"\nBook {book_id} was not found.")
            return

        response.raise_for_status()
        book = response.json()

        print("\nBook Information")
        print("-" * 55)
        print(f"Item number: {book['id']}")
        print(f"Title: {book['title']}")
        print(f"Topic: {book['topic']}")
        print(f"Price: ${book['price']:.2f}")
        print(f"Quantity in stock: {book['quantity']}")
        print("-" * 55)

    except requests.exceptions.RequestException as error:
        print(f"Info request failed: {error}")
    except (ValueError, KeyError, TypeError) as error:
        print(f"Invalid book information: {error}")


def purchase_book(book_id):
    """Purchase a book and display the result."""
    try:
        response = requests.post(
            f"{FRONTEND_URL}/purchase/{book_id}",
            timeout=REQUEST_TIMEOUT
        )

        if response.status_code == 404:
            print(f"\nBook {book_id} was not found.")
            return

        if response.status_code == 409:
            print(f"\nBook {book_id} is out of stock.")
            return

        response.raise_for_status()
        order = response.json()

        print("\nPurchase Result")
        print("-" * 55)
        print(f"bought book {order['title']}")
        print(f"Order ID: {order['order_id']}")
        print(f"Price: ${order['price']:.2f}")
        print(f"Status: {order['status']}")
        print("-" * 55)

    except requests.exceptions.RequestException as error:
        print(f"Purchase failed: {error}")
    except (ValueError, KeyError, TypeError) as error:
        print(f"Invalid purchase response: {error}")


def main():
    """Run the bookstore command-line client."""
    while True:
        print("\n===== Bazar.com Bookstore =====")
        print("1. Search books by topic")
        print("2. View book information")
        print("3. Purchase a book")
        print("4. Exit")

        choice = input("Choose an option: ").strip()

        if choice == "1":
            topic = input("Enter topic: ").strip()

            if topic:
                search_books(topic)
            else:
                print("Topic cannot be empty.")

        elif choice == "2":
            book_id = input("Enter book number: ").strip()

            if book_id.isdigit():
                book_info(int(book_id))
            else:
                print("Please enter a valid book number.")

        elif choice == "3":
            book_id = input("Enter book number to purchase: ").strip()

            if book_id.isdigit():
                purchase_book(int(book_id))
            else:
                print("Please enter a valid book number.")

        elif choice == "4":
            print("\nThank you for shopping with Bazar.com")
            break

        else:
            print("Invalid option. Please try again.")


if __name__ == "__main__":
    main()
