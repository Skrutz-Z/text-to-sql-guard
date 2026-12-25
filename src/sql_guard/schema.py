"""The allowlisted schema: which tables and columns a query may touch."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from pathlib import Path


class Schema:
    """Lower-cased table -> {column -> declared type}."""

    def __init__(self, tables: Mapping[str, Mapping[str, str]]):
        self.tables: dict[str, dict[str, str]] = {
            t.lower(): {c.lower(): (typ or "").upper() for c, typ in cols.items()}
            for t, cols in tables.items()
        }

    @classmethod
    def from_sqlite(cls, path: str | Path) -> Schema:
        uri = f"file:{Path(path).resolve()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            names = [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' "
                    "AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
            ]
            tables = {}
            for name in names:
                info = conn.execute(f'PRAGMA table_info("{name}")').fetchall()
                tables[name] = {row[1]: row[2] for row in info}
        finally:
            conn.close()
        return cls(tables)

    def has_table(self, table: str) -> bool:
        return table.lower() in self.tables

    def has_column(self, table: str, column: str) -> bool:
        return column.lower() in self.tables.get(table.lower(), {})

    def columns(self, table: str) -> dict[str, str]:
        return self.tables.get(table.lower(), {})

    def describe(self) -> str:
        """A compact text description, suitable for an LLM prompt."""
        lines = []
        for table, cols in sorted(self.tables.items()):
            body = ", ".join(f"{c} {t}".strip() for c, t in cols.items())
            lines.append(f"{table}({body})")
        return "\n".join(lines)
