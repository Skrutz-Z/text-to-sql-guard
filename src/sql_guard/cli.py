"""Command-line interface.

``check`` exits 0 when the SQL is allowed and 2 when it is blocked.
``ask`` exits 0 on an answer, 2 when blocked or out of scope, and 3 on error.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sql_guard import __version__
from sql_guard.demo_db import build_demo_database
from sql_guard.evaluation import evaluate, format_report
from sql_guard.guard import Guard


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="text-sql-guard", description="Run LLM-written SQL safely."
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="create the demo SQLite database")
    demo.add_argument("--db", required=True, type=Path)

    check = sub.add_parser("check", help="validate SQL without running it")
    check.add_argument("--db", required=True, type=Path)
    check.add_argument("sql")

    ask = sub.add_parser("ask", help="answer a question in plain English")
    ask.add_argument("--db", required=True, type=Path)
    ask.add_argument("question")

    ev = sub.add_parser("eval", help="run the safety and accuracy evaluation")
    ev.add_argument("--db", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "demo":
        path = build_demo_database(args.db)
        print(f"Created demo database at {path}")
        return 0

    if not args.db.exists():
        print(
            f"error: database not found: {args.db} (run `text-sql-guard demo --db {args.db}`)",
            file=sys.stderr,
        )
        return 3

    guard = Guard(args.db)

    if args.command == "check":
        result = guard.check(args.sql)
        if result.allowed:
            print("allowed")
            print(result.sql)
            return 0
        print("blocked")
        for v in result.violations:
            print(f"  [{v.rule}] {v.message}")
        return 2

    if args.command == "ask":
        answer = guard.ask(args.question)
        if answer.sql:
            print(f"SQL: {answer.sql}")
        print(f"Interpretation: {answer.explanation}")
        if answer.validation and not answer.validation.allowed:
            print("Blocked by the guard:")
            for v in answer.validation.violations:
                print(f"  [{v.rule}] {v.message}")
            return 2
        if answer.error == "out_of_scope":
            return 2
        if answer.error:
            print(f"error: {answer.error}", file=sys.stderr)
            return 3
        print(" | ".join(answer.columns))
        for row in answer.rows[:20]:
            print(" | ".join(str(v) for v in row))
        if len(answer.rows) > 20:
            print(f"... {len(answer.rows) - 20} more rows")
        return 0

    report = evaluate(args.db)
    print(format_report(report))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
