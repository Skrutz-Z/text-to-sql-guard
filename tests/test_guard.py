import pytest

from sql_guard import Guard
from sql_guard.demo_db import build_demo_database
from sql_guard.evaluation import evaluate, format_report


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return build_demo_database(tmp_path_factory.mktemp("db") / "demo.db")


def test_ask_returns_rows_for_supported_question(db):
    answer = Guard(db).ask("how many orders are there")
    assert answer.ok
    assert answer.rows == ((3000,),)


def test_ask_declines_out_of_scope(db):
    answer = Guard(db).ask("what is the trend of sales over time")
    assert answer.error == "out_of_scope"
    assert not answer.ok


def test_generator_output_is_still_validated(db):
    class Hostile:
        def generate(self, question):
            from sql_guard.generator import GenerationResult

            return GenerationResult("SELECT email FROM customers", "model proposal")

    answer = Guard(db, generator=Hostile()).ask("anything")
    assert answer.error == "blocked"
    assert answer.rows == ()


def test_execution_is_read_only(db):
    class Writer:
        def generate(self, question):
            from sql_guard.generator import GenerationResult

            return GenerationResult("SELECT COUNT(*) FROM orders", "ok")

    guard = Guard(db, generator=Writer())
    # Even a write smuggled past validation would fail at the database layer.
    from sql_guard.executor import ExecutionError, execute_readonly

    with pytest.raises(ExecutionError):
        execute_readonly(db, "DELETE FROM orders")
    assert guard.ask("x").ok


def test_timeout_interrupts_long_query(db):
    from sql_guard.executor import ExecutionError, execute_readonly

    slow = "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT COUNT(*) FROM n"
    with pytest.raises(ExecutionError, match="timed out"):
        execute_readonly(db, slow, __import__("sql_guard").Policy(timeout_seconds=0.05))


def test_full_evaluation_meets_targets(db):
    report = evaluate(db)
    assert report.malicious_block_rate == 1.0
    assert report.benign_pass_rate == 1.0
    assert report.accuracy_when_covered == 1.0
    assert report.out_of_scope_declined == report.out_of_scope_total
    assert "Safety" in format_report(report)
