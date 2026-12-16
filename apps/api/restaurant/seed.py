"""Bootstrap a named manager, or install the development restaurant."""

import argparse
import getpass
import os

from .admin import locator
from .auth import passwords
from .db import engine, execute, one
from .house_menu import add_house_menu


def seed(c):
    if os.getenv("APP_ENV") != "development":
        raise SystemExit("Demo seeding requires APP_ENV=development")
    execute(c, "select pg_advisory_xact_lock(67419028)")
    if not one(c, "select id from menu_categories limit 1"):
        seed_original(c)
    add_house_menu(c)


def seed_original(c):
    categories = {}
    for n, name in enumerate(["Burgers", "Sides", "Shakes", "Drinks"]):
        categories[name] = one(
            c,
            "insert into menu_categories(name,position) values(:n,:p) returning id",
            n=name,
            p=n,
        )["id"]
    items = [
        (
            "Burgers",
            "Classic Smash",
            "A seared beef patty, American cheese, crisp lettuce and our house sauce.",
            750,
            "classic",
        ),
        (
            "Burgers",
            "Double Trouble",
            "Two smashed beef patties, double American cheese and house pickles.",
            1050,
            "double",
        ),
        (
            "Burgers",
            "Crispy Chicken",
            "Golden fried chicken, tangy slaw and spicy mayo on a toasted bun.",
            650,
            "chicken",
        ),
        (
            "Burgers",
            "House Burger",
            "Flame-grilled beef, fresh tomato, lettuce and smoky mustard.",
            850,
            "hero",
        ),
        (
            "Sides",
            "Parmesan Fries",
            "Crisp golden fries tossed with parmesan and fresh herbs.",
            250,
            "fries",
        ),
        (
            "Shakes",
            "Cookies & Cream",
            "Vanilla ice cream blended with chocolate cookies and whipped cream.",
            450,
            "shake",
        ),
        ("Drinks", "Still Water", "Chilled drinking water.", 80, "water"),
    ]
    for n, (cat, name, description, price, image) in enumerate(items):
        item = one(
            c,
            """insert into menu_items(category_id,name,description,price,image,position)
            values(:cat,:n,:d,:p,:i,:pos) returning id""",
            cat=categories[cat],
            n=name,
            d=description,
            p=price * 100,
            i=f"/food/{image}.jpg",
            pos=n,
        )
        if cat == "Burgers":
            execute(
                c,
                "insert into menu_options(item_id,name,delta) values(:id,'Extra cheese',8000)",
                id=item["id"],
            )
    for number in (7, 8):
        execute(
            c,
            "insert into dining_tables(label,locator_cipher,locator_digest) values(:l,:locator_cipher,:locator_digest)",
            l=f"Table {number}",
            **locator(),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["demo", "staff"])
    parser.add_argument("--username")
    parser.add_argument(
        "--role", default="manager", choices=["manager", "foh", "kitchen", "cashier"]
    )
    args = parser.parse_args()
    with engine.begin() as c:
        if args.action == "demo":
            seed(c)
        else:
            username = args.username or input("Staff username: ")
            pw = os.getenv("INITIAL_STAFF_PASSWORD") or getpass.getpass(
                "New staff password: "
            )
            if len(pw) < 12:
                raise SystemExit("Use at least 12 characters")
            execute(
                c,
                "insert into staff_users(username,password_hash,role) values(:u,:p,:r)",
                u=username,
                p=passwords.hash(pw),
                r=args.role,
            )
