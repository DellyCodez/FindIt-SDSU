"""Make a staff login. Run this on your own machine or the server shell."""
import argparse
from getpass import getpass

from app.portal import EMAIL
from app.storage import SQLiteStore
from app.workspace import create_account


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("email")
    args = parser.parse_args()
    email = args.email.strip().casefold()
    name = args.name.strip()
    if not 2 <= len(name) <= 80 or not 5 <= len(email) <= 120 or not EMAIL.fullmatch(email):
        parser.error("Enter a valid name and email address.")
    password = getpass("Staff password: ")
    if not 12 <= len(password) <= 128 or password != getpass("Confirm staff password: "):
        parser.error("Use 12 to 128 characters and enter the same password twice.")
    if create_account(SQLiteStore(), name, email, password, staff=True) is None:
        parser.error("This email already has an account. Use a distinct staff address.")
    print("Staff account created.")


if __name__ == "__main__":
    main()
