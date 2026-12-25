"""Tunable limits and allowlists applied to every query."""

from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT_ALLOWED_FUNCTIONS = frozenset(
    {
        "strftime",
        "julianday",
        "date",
        "datetime",
        "time",
        "printf",
        "iif",
        "ifnull",
        "group_concat",
        "total",
        "typeof",
        "instr",
        "hex",
        "quote",
    }
)
DEFAULT_FORBIDDEN_FUNCTIONS = frozenset(
    {"load_extension", "readfile", "writefile", "edit", "fts3_tokenizer"}
)


@dataclass(frozen=True)
class Policy:
    """Limits and allowlists. Defaults are conservative; loosen them deliberately."""

    max_rows: int = 1000
    max_joins: int = 3
    max_selects: int = 6
    timeout_seconds: float = 2.0
    # "table.column" pairs that may never be read, for example personal data.
    denied_columns: frozenset[str] = field(default_factory=lambda: frozenset({"customers.email"}))
    allowed_functions: frozenset[str] = DEFAULT_ALLOWED_FUNCTIONS
    forbidden_functions: frozenset[str] = DEFAULT_FORBIDDEN_FUNCTIONS
