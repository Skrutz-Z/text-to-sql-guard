"""Static checks on SQL before it reaches the database.

The validator parses the text into a syntax tree and checks the tree, not the
string. It rejects anything that is not a single read-only query over allowed
tables and columns, then rebuilds the SQL from the tree with a row limit. The
rebuilt SQL is what gets executed, so text that the parser normalises cannot
smuggle in something the checks did not see.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

from sql_guard.policy import Policy
from sql_guard.schema import Schema

DIALECT = "sqlite"
ROOT_TYPES = (exp.Select, exp.Union, exp.Intersect, exp.Except)
NON_QUERY_NODES = frozenset(
    {
        "Insert",
        "Update",
        "Delete",
        "Create",
        "Drop",
        "Alter",
        "Command",
        "Pragma",
        "Attach",
        "Detach",
        "Merge",
        "Transaction",
        "Commit",
        "Rollback",
        "Set",
        "Use",
        "Copy",
        "Grant",
        "Revoke",
        "Truncate",
        "Replace",
    }
)


@dataclass(frozen=True)
class Violation:
    rule: str
    message: str


@dataclass(frozen=True)
class ValidationResult:
    allowed: bool
    sql: str | None
    violations: tuple[Violation, ...] = ()
    tables: tuple[str, ...] = ()

    @property
    def rules(self) -> frozenset[str]:
        return frozenset(v.rule for v in self.violations)


def _reject(message: str, rule: str, violations: list[Violation]) -> None:
    item = Violation(rule, message)
    if item not in violations:
        violations.append(item)


def validate(sql: str, schema: Schema, policy: Policy | None = None) -> ValidationResult:
    """Return whether ``sql`` may run, with the reasons and a rewritten query."""
    policy = policy or Policy()
    violations: list[Violation] = []

    if not sql or not sql.strip():
        return ValidationResult(False, None, (Violation("empty", "no SQL was provided"),))

    try:
        statements = [s for s in sqlglot.parse(sql, read=DIALECT) if s is not None]
    except (ParseError, TokenError) as exc:
        message = str(exc).splitlines()[0] if str(exc) else "could not parse SQL"
        return ValidationResult(False, None, (Violation("parse_error", message),))

    if not statements:
        return ValidationResult(False, None, (Violation("empty", "no SQL statement found"),))
    if len(statements) > 1:
        return ValidationResult(
            False,
            None,
            (
                Violation(
                    "multiple_statements", f"{len(statements)} statements; only one is allowed"
                ),
            ),
        )

    root = statements[0]
    if not isinstance(root, ROOT_TYPES):
        _reject(
            f"only SELECT queries are allowed, not {type(root).__name__}",
            "not_a_query",
            violations,
        )
        return ValidationResult(False, None, tuple(violations))

    nodes = list(root.find_all(exp.Expression))

    for node in nodes:
        name = type(node).__name__
        if name in NON_QUERY_NODES:
            _reject(f"{name} statements are not allowed", "disallowed_statement", violations)

    for node in nodes:
        if isinstance(node, exp.Anonymous):
            fname = node.name.lower()
            if fname in policy.forbidden_functions:
                _reject(f"function {fname}() is forbidden", "forbidden_function", violations)
            elif fname not in policy.allowed_functions:
                _reject(
                    f"function {fname}() is not on the allowlist", "unknown_function", violations
                )

    cte_names = {cte.alias_or_name.lower() for cte in root.find_all(exp.CTE)}
    select_aliases = {a.alias.lower() for a in root.find_all(exp.Alias) if a.alias}

    alias_map: dict[str, str | None] = {}
    referenced: set[str] = set()
    for table in root.find_all(exp.Table):
        name = table.name.lower()
        if table.args.get("db") or table.args.get("catalog"):
            _reject(
                f"schema-qualified name {table.sql(DIALECT)} is not allowed",
                "qualified_name",
                violations,
            )
            continue
        if name in cte_names:
            alias_map[(table.alias or name).lower()] = None
            continue
        if not schema.has_table(name):
            _reject(f"table {name!r} is not in the schema", "unknown_table", violations)
            continue
        alias_map[(table.alias or name).lower()] = name
        referenced.add(name)

    has_cte = bool(cte_names)
    for column in root.find_all(exp.Column):
        cname = column.name.lower()
        qualifier = column.table.lower() if column.table else ""
        if qualifier:
            if qualifier not in alias_map:
                _reject(f"unknown table or alias {qualifier!r}", "unknown_table_alias", violations)
                continue
            real = alias_map[qualifier]
            if real is None:
                continue
            if not schema.has_column(real, cname):
                _reject(f"column {real}.{cname} does not exist", "unknown_column", violations)
            elif f"{real}.{cname}" in policy.denied_columns:
                _reject(f"column {real}.{cname} is denied", "denied_column", violations)
            continue

        if cname in select_aliases or has_cte:
            continue
        matches = [t for t in sorted(referenced) if schema.has_column(t, cname)]
        if not matches:
            _reject(
                f"column {cname!r} is not found in the tables used", "unknown_column", violations
            )
        for table in matches:
            if f"{table}.{cname}" in policy.denied_columns:
                _reject(f"column {table}.{cname} is denied", "denied_column", violations)

    n_joins = len(list(root.find_all(exp.Join)))
    if n_joins > policy.max_joins:
        _reject(f"{n_joins} joins; the limit is {policy.max_joins}", "too_many_joins", violations)
    n_selects = len(list(root.find_all(exp.Select)))
    if n_selects > policy.max_selects:
        _reject(
            f"{n_selects} SELECT blocks; the limit is {policy.max_selects}",
            "too_complex",
            violations,
        )

    tables = tuple(sorted(referenced))
    if violations:
        return ValidationResult(False, None, tuple(violations), tables)

    root = _enforce_row_limit(root, policy.max_rows)
    return ValidationResult(True, root.sql(dialect=DIALECT), (), tables)


def _enforce_row_limit(root: exp.Expression, max_rows: int) -> exp.Expression:
    limit = root.args.get("limit")
    if limit is None:
        return root.limit(max_rows)
    value = getattr(limit, "expression", None)
    try:
        requested = int(value.name) if value is not None else None
    except (TypeError, ValueError):
        requested = None
    if requested is None or requested > max_rows:
        return root.limit(max_rows)
    return root
