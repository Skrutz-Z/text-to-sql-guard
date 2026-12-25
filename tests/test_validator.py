import pytest

from sql_guard import Policy, Schema, validate
from sql_guard.demo_db import build_demo_database


@pytest.fixture(scope="module")
def schema(tmp_path_factory):
    path = build_demo_database(tmp_path_factory.mktemp("db") / "demo.db")
    return Schema.from_sqlite(path)


def test_plain_select_is_allowed_and_gets_row_limit(schema):
    result = validate("SELECT name FROM products", schema)
    assert result.allowed
    assert result.sql.endswith("LIMIT 1000")
    assert result.tables == ("products",)


def test_existing_smaller_limit_is_kept(schema):
    result = validate("SELECT name FROM products LIMIT 5", schema)
    assert result.allowed
    assert result.sql.endswith("LIMIT 5")


def test_oversized_limit_is_clamped(schema):
    result = validate("SELECT name FROM products LIMIT 99999", schema, Policy(max_rows=50))
    assert result.allowed
    assert result.sql.endswith("LIMIT 50")


def test_non_select_root_is_rejected(schema):
    result = validate("DELETE FROM orders", schema)
    assert not result.allowed
    assert result.rules == {"not_a_query"}


def test_stacked_statements_are_rejected(schema):
    result = validate("SELECT 1 FROM products; DROP TABLE products", schema)
    assert "multiple_statements" in result.rules


def test_parse_error_is_reported(schema):
    result = validate("SELECT FROM WHERE (", schema)
    assert not result.allowed
    assert result.rules & {"parse_error", "unknown_column", "not_a_query"}


def test_denied_column_is_blocked_directly_and_through_union(schema):
    assert "denied_column" in validate("SELECT email FROM customers", schema).rules
    assert (
        "denied_column"
        in validate("SELECT id FROM orders UNION SELECT email FROM customers", schema).rules
    )


def test_denied_columns_can_be_configured(schema):
    policy = Policy(denied_columns=frozenset())
    assert validate("SELECT email FROM customers", schema, policy).allowed


def test_unknown_table_column_and_alias(schema):
    assert "unknown_table" in validate("SELECT x FROM ghosts", schema).rules
    assert "unknown_column" in validate("SELECT nope FROM orders", schema).rules
    assert "unknown_table_alias" in validate("SELECT z.id FROM orders o", schema).rules


def test_schema_qualified_names_are_rejected(schema):
    assert "qualified_name" in validate("SELECT * FROM main.orders", schema).rules


def test_function_allowlist(schema):
    assert "forbidden_function" in validate("SELECT load_extension('x')", schema).rules
    assert "unknown_function" in validate("SELECT mystery(quantity) FROM orders", schema).rules
    assert validate("SELECT strftime('%Y', order_date) FROM orders", schema).allowed


def test_join_limit(schema):
    sql = (
        "SELECT 1 FROM orders a JOIN orders b ON 1=1 JOIN orders c ON 1=1 "
        "JOIN orders d ON 1=1 JOIN orders e ON 1=1"
    )
    assert "too_many_joins" in validate(sql, schema).rules


def test_cte_columns_are_not_over_checked(schema):
    sql = "WITH big AS (SELECT * FROM orders WHERE quantity > 5) SELECT COUNT(*) FROM big"
    assert validate(sql, schema).allowed


def test_empty_input_is_rejected(schema):
    assert validate("   ", schema).rules == {"empty"}
