"""Question-to-SQL generators.

``TemplateGenerator`` is deterministic and runs offline. It understands three
question shapes: counts, aggregates grouped by a dimension, and top-N rankings.
Anything else returns no SQL, so the caller can say the question is out of scope.

Any other generator, for example an LLM call, can implement the ``SQLGenerator``
protocol. Its output still goes through the same validator.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from sql_guard.schema import Schema


@dataclass(frozen=True)
class GenerationResult:
    sql: str | None
    explanation: str


class SQLGenerator(Protocol):
    def generate(self, question: str) -> GenerationResult: ...


AGGREGATES = {
    "total": "SUM",
    "sum": "SUM",
    "average": "AVG",
    "avg": "AVG",
    "mean": "AVG",
    "maximum": "MAX",
    "max": "MAX",
    "highest": "MAX",
    "minimum": "MIN",
    "min": "MIN",
    "lowest": "MIN",
}
NUMERIC_TYPES = ("INT", "REAL", "NUM", "FLOAT", "DOUBLE", "DEC")
SYNONYMS = {"client": "customer", "buyer": "customer", "item": "product", "sale": "order"}

COUNT_RE = re.compile(
    r"^(?:how many|count of|count|number of)\s+(?P<entity>.+?)(?:\s+(?:are|is|do|did|have|has|were|was|there|in|from|with)\b.*)?$"
)
AGG_BY_RE = re.compile(
    r"^(?P<agg>" + "|".join(AGGREGATES) + r")\s+(?P<measure>.+?)\s+by\s+(?P<dim>.+)$"
)
TOP_RE = re.compile(
    r"^top\s+(?P<n>\d+)\s+(?P<dim>.+?)\s+by\s+(?P<agg>"
    + "|".join(AGGREGATES)
    + r")\s+(?P<measure>.+)$"
)


def _singular(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def _norm(text: str) -> str:
    return " ".join(_singular(w) for w in re.sub(r"[_\-]", " ", text.lower()).split())


class TemplateGenerator:
    def __init__(self, schema: Schema):
        self.schema = schema

    def generate(self, question: str) -> GenerationResult:
        q = " ".join(question.lower().strip().rstrip("?.!").split())
        if not q:
            return GenerationResult(None, "The question is empty.")

        if m := COUNT_RE.match(q):
            table = self._resolve_table(m.group("entity"))
            if table is None:
                return GenerationResult(
                    None, f"I could not match '{m.group('entity')}' to a table."
                )
            return GenerationResult(
                f"SELECT COUNT(*) AS n FROM {table}",
                f"Counted rows in {table}.",
            )

        if m := TOP_RE.match(q):
            return self._aggregate(
                m.group("dim"), m.group("agg"), m.group("measure"), limit=int(m.group("n"))
            )

        if m := AGG_BY_RE.match(q):
            return self._aggregate(m.group("dim"), m.group("agg"), m.group("measure"))

        return GenerationResult(
            None,
            "This question shape is not supported. Try 'how many <table>', "
            "'total <measure> by <dimension>', or 'top <n> <dimension> by <measure>'.",
        )

    # --- resolution helpers -------------------------------------------------

    def _resolve_table(self, phrase: str) -> str | None:
        target = _norm(SYNONYMS.get(_norm(phrase), phrase))
        for table in self.schema.tables:
            if _norm(table) == target:
                return table
        return None

    def _resolve_column(self, phrase: str, numeric: bool) -> list[tuple[str, str]]:
        target = _norm(phrase)
        found = []
        for table, cols in self.schema.tables.items():
            for column, typ in cols.items():
                if _norm(column) == target and (not numeric or self._is_numeric(typ)):
                    found.append((table, column))
        return found

    @staticmethod
    def _is_numeric(declared: str) -> bool:
        return any(token in declared for token in NUMERIC_TYPES)

    def _aggregate(
        self, dim: str, agg_word: str, measure: str, limit: int | None = None
    ) -> GenerationResult:
        func = AGGREGATES[agg_word]
        measures = self._resolve_column(measure, numeric=True)
        if not measures:
            return GenerationResult(None, f"I could not find a numeric column called '{measure}'.")
        m_table, m_col = measures[0]

        dims = self._resolve_column(dim, numeric=False)
        if dims:
            d_table, d_col = dims[0]
        elif self._resolve_table(dim) is not None:
            d_table = self._resolve_table(dim)
            d_col = "name" if self.schema.has_column(d_table, "name") else None
            if d_col is None:
                return GenerationResult(None, f"'{dim}' has no name column to group by.")
        else:
            return GenerationResult(None, f"I could not find a column called '{dim}'.")

        join = ""
        if d_table != m_table:
            fk = f"{_singular(d_table)}_id"
            if self.schema.has_column(m_table, fk) and self.schema.has_column(d_table, "id"):
                join = f" JOIN {d_table} ON {m_table}.{fk} = {d_table}.id"
            else:
                return GenerationResult(
                    None,
                    f"I could not find how {m_table} connects to {d_table}.",
                )

        alias = f"{func.lower()}_{m_col}"
        sql = (
            f"SELECT {d_table}.{d_col} AS {d_col}, {func}({m_table}.{m_col}) AS {alias} "
            f"FROM {m_table}{join} GROUP BY {d_table}.{d_col} ORDER BY {alias} DESC"
        )
        if limit is not None:
            sql += f" LIMIT {limit}"
        explanation = (
            f"Read '{measure}' as {m_table}.{m_col}, '{dim}' as {d_table}.{d_col}, "
            f"and '{agg_word}' as {func}."
        )
        return GenerationResult(sql, explanation)
