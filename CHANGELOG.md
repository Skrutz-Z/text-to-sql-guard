# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-12-25

### Added

- Parse-tree validator with rules for statement type, multiple statements,
  function allowlist, unknown tables and columns, schema-qualified names,
  denied columns, join and SELECT limits.
- Row-limit rewrite on every allowed query.
- Read-only SQLite executor with a progress-handler timeout and row cap.
- Template generator for counts, grouped aggregates and top-N questions, with
  automatic foreign-key joins.
- `SQLGenerator` protocol so any model can be plugged in behind the same checks.
- `text-sql-guard` command with `demo`, `check`, `ask` and `eval` subcommands.
- Labelled evaluation set (22 malicious, 19 benign, 10 questions, 4 out of scope)
  and tests, with CI on Python 3.10 and 3.12.
