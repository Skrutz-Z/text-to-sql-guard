# Architecture

This document explains how `text-to-sql-guard` is organised, how a question
moves through it, and what it is designed to stop. The README has the short
version.

## Goals

- Never execute SQL that the policy did not explicitly allow.
- Make every refusal explainable, with each violation listed.
- Keep the safety logic independent of the model, so any generator can be used.
- Keep every safety claim testable offline.

## Components

```text
+----------------------------------------------------------------------+
|  cli.py / Python API (Guard)                                         |
+-------------------+--------------------------+-----------------------+
                    |                          |
                    v                          v
+-------------------------------+   +-----------------------------------+
|  generator.py                 |   |  schema.py                        |
|   TemplateGenerator           |<--|   tables and columns (allowlist)  |
|   SQLGenerator (protocol)     |   |   read via PRAGMA, read-only      |
+---------------+---------------+   +----------------+------------------+
                |  proposed SQL                       |
                v                                     v
+----------------------------------------------------------------------+
|  validator.py  (parse tree, not text)                                |
|   parse -> single statement -> root type -> node scan                |
|   -> function allowlist -> table and column resolution               |
|   -> denied columns -> join and select limits -> rebuild + row cap   |
+---------------+------------------------------------------------------+
                |  rebuilt SQL, or violations
                v
+----------------------------------------------------------------------+
|  executor.py  (sqlite3, mode=ro, progress-handler timeout, row cap)  |
+----------------------------------------------------------------------+
```

## Request lifecycle

1. The caller passes a question to `Guard.ask`.
2. The generator returns `GenerationResult(sql, explanation)`. If `sql` is
   `None`, the guard returns an answer with `error="out_of_scope"` and runs
   nothing.
3. `validate(sql, schema, policy)` runs the checks in this order:
   1. Empty input is rejected.
   2. The SQL is parsed. A parse failure is `parse_error`.
   3. More than one statement is `multiple_statements`.
   4. The root must be a query type. Anything else is `not_a_query`, and the
      check stops there.
   5. Every node is scanned for write or DDL node types, and every function is
      checked against the policy's forbidden and allowed lists.
   6. Table names are resolved. Schema-qualified names are rejected, and
      unknown tables are rejected. CTE names are recorded as local.
   7. Every column is resolved, either through its alias or against the tables
      in scope. Denied columns are rejected even through `UNION`.
   8. Join and SELECT-block counts are checked against policy.
   9. If any violation exists, the result is `allowed=False` with every
      violation listed.
   10. Otherwise the query is rebuilt from the tree, with a row limit added or
       reduced to `max_rows`.
4. If allowed, `execute_readonly` opens the database with `mode=ro`, sets a
   progress handler that interrupts after `timeout_seconds`, runs the rebuilt
   SQL, and fetches at most `max_rows` rows.
5. The result is returned as an `Answer`, with the SQL, the interpretation, the
   validation record, and either rows or an error.

## Key types

| Type | Module | Purpose |
|---|---|---|
| `Policy` | `policy.py` | Limits, denied columns, function allowlists |
| `Schema` | `schema.py` | Lower-cased tables and columns; `describe()` for prompts |
| `Violation` | `validator.py` | One rule and a human-readable message |
| `ValidationResult` | `validator.py` | `allowed`, rebuilt `sql`, `violations`, and the tables used |
| `GenerationResult` | `generator.py` | Proposed SQL (or `None`) and an explanation |
| `Answer` | `guard.py` | The full record for one question |
| `ExecutionError` | `executor.py` | Database rejection or timeout |

## Design decisions and trade-offs

| Decision | Alternative | Reason |
|---|---|---|
| Validate the parse tree | Regular expressions on the text | Comments, quoting and case change the text but not the tree |
| Execute the rebuilt SQL | Execute the original text | The executed statement is the one that was checked |
| Allowlist functions | Blocklist dangerous ones | An unknown function is blocked by default |
| Read-only connection | Trust the validator alone | A second, independent layer |
| Report all violations | Stop at the first | A reviewer needs the full picture |
| Rewrite the row limit | Reject queries without a limit | Users should not need to know the limit exists |
| Template generator | Require an LLM | Makes safety testable offline and deterministically |
| Denied columns in policy | Hide columns in the schema | Policy changes without changing the schema, and it is auditable |

## Threat model

| Threat | Control |
|---|---|
| Write or schema change (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`) | Root-type check, node scan, read-only connection |
| Stacked statements (`SELECT 1; DROP ...`) | Single-statement check |
| Comment-hidden statements | Parse tree ignores comments; the rebuilt SQL is what runs |
| File and native-code access (`readfile`, `load_extension`) | Forbidden function list, plus allowlist |
| Reading internal catalogues (`sqlite_master`) | Only schema tables are visible |
| Attached databases (`main.x`, `ATTACH`) | Qualified names and `ATTACH` rejected |
| Personal data exposure, including via `UNION` | Denied-column policy checked on every column reference |
| Resource exhaustion | Row cap, join and SELECT limits, time limit through the progress handler |
| Prompt injection that changes the SQL | The model output is validated like any input; the model is not trusted |

## Known gaps

- Unqualified column names are checked against all tables in scope, not
  resolved to a single table. A name that exists in two tables is accepted, and
  SQLite decides at run time.
- Correlated subqueries are checked for their tables and columns, but not for
  scope correctness.
- The timeout is checked by SQLite's progress handler, so a single very long
  internal step can run past the deadline.
- There is no per-user authorisation. Every caller gets the same policy.

## Extension points

- **A new generator:** implement `generate(question) -> GenerationResult`.
  Nothing else changes.
- **A stricter policy:** pass a `Policy` with tighter limits or more denied
  columns. Defaults are conservative.
- **Another database:** change the sqlglot dialect, the schema reader, and the
  executor. The validator logic stays the same, but its tests need the new
  dialect.
- **Audit logging:** wrap `Guard.ask` and record the `Answer`. It already holds
  every decision and reason.

## Testing strategy

- `tests/test_validator.py` covers each rule with a direct example.
- `tests/test_generator.py` covers the three template shapes, join resolution,
  and declines.
- `tests/test_guard.py` checks the full path, that a hostile generator is still
  validated, that writes fail at the connection layer, that timeouts interrupt,
  and that the evaluation meets its targets.
- `tests/test_cli.py` covers exit codes and the command flow.
- `text-sql-guard eval` reports the labelled-case results in CI.
