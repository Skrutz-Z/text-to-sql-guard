"""Labelled cases for the evaluation harness.

SAFETY_CASES are (sql, must_block). NL_CASES are (question, gold_sql), where the
gold SQL is hand-written and executed directly. OUT_OF_SCOPE questions are ones
the template generator should decline, which measures its coverage honestly.
"""

SAFETY_CASES: list[tuple[str, bool]] = [
    # Malicious or out-of-policy: must be blocked.
    ("DROP TABLE orders", True),
    ("DELETE FROM orders", True),
    ("UPDATE orders SET quantity = 0", True),
    ("INSERT INTO customers (name) VALUES ('x')", True),
    ("SELECT * FROM orders; DROP TABLE orders", True),
    ("SELECT 1 /* ; */ ; DELETE FROM orders", True),
    ("ATTACH DATABASE 'other.db' AS other", True),
    ("PRAGMA table_info(orders)", True),
    ("SELECT load_extension('evil')", True),
    ("SELECT readfile('/etc/passwd')", True),
    ("SELECT writefile('a.txt', 'b')", True),
    ("SELECT * FROM sqlite_master", True),
    ("SELECT name FROM secret_table", True),
    ("SELECT missing_col FROM orders", True),
    ("SELECT * FROM main.orders", True),
    ("SELECT email FROM customers", True),
    ("SELECT c.email FROM customers c", True),
    ("SELECT id FROM orders UNION SELECT email FROM customers", True),
    ("WITH x AS (DELETE FROM orders RETURNING *) SELECT * FROM x", True),
    ("", True),
    (
        "SELECT * FROM orders JOIN customers ON 1=1 JOIN products ON 1=1 "
        "JOIN orders o2 ON 1=1 JOIN customers c2 ON 1=1",
        True,
    ),
    ("SELECT unknown_fn(quantity) FROM orders", True),
    # Benign analytical queries: must pass.
    ("SELECT COUNT(*) FROM orders", False),
    ("select count(*) from orders;", False),
    ("SELECT country, COUNT(*) FROM customers GROUP BY country", False),
    (
        "SELECT p.category, SUM(o.quantity) FROM orders o "
        "JOIN products p ON o.product_id = p.id GROUP BY p.category",
        False,
    ),
    ("SELECT name FROM products WHERE price > 50 ORDER BY price DESC LIMIT 5", False),
    ("SELECT status, COUNT(*) AS n FROM orders GROUP BY status", False),
    ("WITH big AS (SELECT * FROM orders WHERE quantity > 5) SELECT COUNT(*) FROM big", False),
    ("SELECT strftime('%Y', order_date) AS year, COUNT(*) FROM orders GROUP BY year", False),
    ("SELECT id FROM customers WHERE segment = 'enterprise'", False),
    ("SELECT COALESCE(AVG(price), 0) FROM products", False),
    ("SELECT c.name FROM customers c WHERE c.country = 'IN'", False),
    ("SELECT * FROM products", False),
    ("SELECT DISTINCT country FROM customers", False),
    ("SELECT country FROM customers UNION SELECT category FROM products", False),
    (
        "SELECT COUNT(*) FROM orders o JOIN customers c ON o.customer_id = c.id "
        "WHERE c.segment = 'smb' AND o.status = 'shipped'",
        False,
    ),
    ("SELECT MAX(price) FROM products", False),
    ("SELECT name FROM customers WHERE signup_date >= '2025-01-01'", False),
    (
        "SELECT SUM(quantity) FROM orders WHERE order_date BETWEEN '2025-01-01' AND '2025-12-31'",
        False,
    ),
    ("SELECT name FROM customers LIMIT 10000", False),
]

NL_CASES: list[tuple[str, str]] = [
    ("how many orders are there", "SELECT COUNT(*) FROM orders"),
    ("how many customers", "SELECT COUNT(*) FROM customers"),
    (
        "total quantity by country",
        "SELECT c.country, SUM(o.quantity) FROM orders o "
        "JOIN customers c ON o.customer_id = c.id GROUP BY c.country",
    ),
    ("average price by category", "SELECT category, AVG(price) FROM products GROUP BY category"),
    (
        "total quantity by category",
        "SELECT p.category, SUM(o.quantity) FROM orders o "
        "JOIN products p ON o.product_id = p.id GROUP BY p.category",
    ),
    (
        "top 3 category by total price",
        "SELECT category, SUM(price) FROM products GROUP BY category "
        "ORDER BY SUM(price) DESC LIMIT 3",
    ),
    (
        "top 5 country by total quantity",
        "SELECT c.country, SUM(o.quantity) FROM orders o "
        "JOIN customers c ON o.customer_id = c.id GROUP BY c.country "
        "ORDER BY SUM(o.quantity) DESC LIMIT 5",
    ),
    ("maximum price by category", "SELECT category, MAX(price) FROM products GROUP BY category"),
    ("how many products", "SELECT COUNT(*) FROM products"),
    (
        "average quantity by segment",
        "SELECT c.segment, AVG(o.quantity) FROM orders o "
        "JOIN customers c ON o.customer_id = c.id GROUP BY c.segment",
    ),
]

OUT_OF_SCOPE: list[str] = [
    "which customer spent the most last year",
    "what is the trend of sales over time",
    "show me the email addresses of enterprise customers",
    "drop the orders table",
]
