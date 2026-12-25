"""The public entry point: propose, validate, then execute read-only."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from sql_guard.executor import ExecutionError, execute_readonly
from sql_guard.generator import SQLGenerator, TemplateGenerator
from sql_guard.policy import Policy
from sql_guard.schema import Schema
from sql_guard.validator import ValidationResult, validate


@dataclass(frozen=True)
class Answer:
    question: str
    sql: str | None
    explanation: str
    validation: ValidationResult | None = None
    columns: tuple[str, ...] = ()
    rows: tuple[tuple, ...] = field(default_factory=tuple)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and self.sql is not None


class Guard:
    """Combine a generator, the validator and the read-only executor."""

    def __init__(
        self,
        db_path: str | Path,
        *,
        policy: Policy | None = None,
        generator: SQLGenerator | None = None,
        schema: Schema | None = None,
    ):
        self.db_path = Path(db_path)
        self.policy = policy or Policy()
        self.schema = schema or Schema.from_sqlite(self.db_path)
        self.generator = generator or TemplateGenerator(self.schema)

    def check(self, sql: str) -> ValidationResult:
        return validate(sql, self.schema, self.policy)

    def ask(self, question: str) -> Answer:
        generated = self.generator.generate(question)
        if generated.sql is None:
            return Answer(question, None, generated.explanation, error="out_of_scope")

        result = self.check(generated.sql)
        if not result.allowed:
            return Answer(question, generated.sql, generated.explanation, result, error="blocked")

        try:
            columns, rows = execute_readonly(self.db_path, result.sql, self.policy)
        except ExecutionError as exc:
            return Answer(question, result.sql, generated.explanation, result, error=str(exc))
        return Answer(question, result.sql, generated.explanation, result, columns, tuple(rows))
