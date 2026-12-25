import pytest

from sql_guard import Schema
from sql_guard.demo_db import build_demo_database
from sql_guard.generator import TemplateGenerator


@pytest.fixture(scope="module")
def gen(tmp_path_factory):
    path = build_demo_database(tmp_path_factory.mktemp("db") / "demo.db")
    return TemplateGenerator(Schema.from_sqlite(path))


def test_count_question(gen):
    result = gen.generate("How many orders are there?")
    assert result.sql == "SELECT COUNT(*) AS n FROM orders"


def test_cross_table_aggregate_joins_through_foreign_key(gen):
    result = gen.generate("total quantity by country")
    assert "JOIN customers ON orders.customer_id = customers.id" in result.sql
    assert "SUM(orders.quantity)" in result.sql
    assert "GROUP BY customers.country" in result.sql


def test_top_n_has_limit_and_descending_order(gen):
    result = gen.generate("top 3 category by total price")
    assert result.sql.endswith("LIMIT 3")
    assert "DESC" in result.sql


def test_explanation_says_how_words_were_read(gen):
    assert "orders.quantity" in gen.generate("total quantity by country").explanation


def test_unsupported_shape_returns_no_sql(gen):
    result = gen.generate("what is the trend of sales over time")
    assert result.sql is None
    assert "not supported" in result.explanation


def test_unknown_measure_declines(gen):
    assert gen.generate("total flavour by country").sql is None


def test_empty_question_declines(gen):
    assert gen.generate("   ").sql is None
