"""A small deterministic SQLite database for demos, tests and evaluation."""

from __future__ import annotations

import random
import sqlite3
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT,
    country TEXT,
    segment TEXT,
    signup_date TEXT
);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT,
    price REAL
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    product_id INTEGER REFERENCES products(id),
    quantity INTEGER,
    order_date TEXT,
    status TEXT
);
"""


def build_demo_database(path: str | Path, seed: int = 11) -> Path:
    """Create (or replace) the demo database and return its path."""
    rng = random.Random(seed)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    countries = ["US", "IN", "GB", "DE", "BR"]
    segments = ["enterprise", "smb", "consumer"]
    categories = ["software", "hardware", "services", "training"]
    statuses = ["shipped", "pending", "cancelled"]

    customers = [
        (
            i,
            f"Customer {i}",
            f"user{i}@example.com",
            rng.choice(countries),
            rng.choice(segments),
            f"{rng.randint(2022, 2025)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
        )
        for i in range(1, 301)
    ]
    products = [
        (i, f"Product {i}", rng.choice(categories), round(rng.uniform(5, 500), 2))
        for i in range(1, 41)
    ]
    orders = [
        (
            i,
            rng.randint(1, 300),
            rng.randint(1, 40),
            rng.randint(1, 10),
            f"2025-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
            rng.choices(statuses, weights=[0.8, 0.12, 0.08])[0],
        )
        for i in range(1, 3001)
    ]

    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?)", customers)
        conn.executemany("INSERT INTO products VALUES (?,?,?,?)", products)
        conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?)", orders)
        conn.commit()
    finally:
        conn.close()
    return path
