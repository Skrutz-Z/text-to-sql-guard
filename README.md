# text-to-sql-guard

[![CI](https://github.com/Skrutz-Z/text-to-sql-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/Skrutz-Z/text-to-sql-guard/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Language models can write SQL, but they should not run it unchecked. This
project sits between a question, a generated query, and a database. It
**proposes** SQL, then **validates** the parsed query against an allowlisted
schema and a set of rules, and only then **executes** the rebuilt query against
SQLite in read-only mode with a time limit.

The core idea is that the model proposes and the guard disposes. The guard
never trusts the text it receives. It parses the text, checks the syntax tree,
and runs the SQL it rebuilt from that tree.

## Contents

- [Why it exists](#why-it-exists)
- [Architecture at a glance](#architecture-at-a-glance)
- [What is blocked and why](#what-is-blocked-and-why)
- [Quick start](#quick-start)
- [Usage](#usage)
- [Evaluation](#evaluation)
- [Design decisions](#design-decisions)
- [Limitations and threat model](#limitations-and-threat-model)
- [Project layout](#project-layout)
- [Development](#development)
- [Roadmap](#roadmap)
- [License](#license)

## Why it exists

Text-to-SQL systems fail in two ways. The first is wrong answers: the query runs
but joins the wrong tables. The second is unsafe actions: a generated statement
writes, drops, reads personal columns, or runs forever. Most demos only address
the first. Teams that let real users ask questions need both fixed, and need a
record of what was allowed and why.

This project treats safety as a property of the execution path, not of the
prompt. Even a model that is tricked into writing `DROP TABLE` cannot get that
statement executed, because the guard rejects it before the database sees it,
and the database connection is read-only as a second layer.

## Architecture at a glance

```text
  question ──► Generator ──► proposed SQL ──► Validator ──► rebuilt SQL ──► Executor ──► rows
              (template or                    (parse tree,               (read-only,
               any LLM)                        allowlists, limits)        time limit)
                                                    │
                                                    ▼
                                             reasons if blocked
```

| Layer | Module | Responsibility |
|---|---|---|
| Schema | `schema.py` | Read tables and columns from SQLite in read-only mode. This is the allowlist. |
| Generator | `generator.py` | Turn a question into SQL. A deterministic template generator ships with the project. A protocol lets an LLM plug in. |
| Validator | `validator.py` | Parse into a syntax tree and check it. Returns every violation, plus rebuilt SQL with a row limit. |
| Policy | `policy.py` | The tunable limits: row cap, join cap, timeout, denied columns, function allowlist. |
| Executor | `executor.py` | Open the database read-only, run the rebuilt SQL, enforce the timeout, cap the rows. |
| Guard | `guard.py` | The public API. It joins generator, validator and executor and returns an `Answer`. |
| Evaluation | `evaluation.py`, `cases.py` | Labelled safety and accuracy cases, and a report. |
| Interface | `cli.py` | `demo`, `check`, `ask` and `eval` commands. |

The guard always runs the same path: generate, validate, execute. A
generator can be swapped without changing any safety logic.

For components, data flow, and the threat model in detail, see
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## What is blocked and why

| Rule | Example | Why |
|---|---|---|
| `not_a_query` / `disallowed_statement` | `DELETE FROM orders`, `PRAGMA table_info(orders)` | Only read-only `SELECT`, `UNION`, `INTERSECT` and `EXCEPT` are allowed |
| `multiple_statements` | `SELECT 1; DROP TABLE orders` | Stacked statements are a common injection route |
| `forbidden_function` | `load_extension(...)`, `readfile(...)` | These reach the file system or load native code |
| `unknown_function` | `mystery(quantity)` | Functions must be on an explicit allowlist |
| `unknown_table` | `sqlite_master`, `secret_table` | Only schema tables are visible, including internal catalogues |
| `qualified_name` | `main.orders` | Schema-qualified names could reach attached databases |
| `unknown_column` / `unknown_table_alias` | `SELECT missing FROM orders` | Catches hallucinated columns before they fail at runtime |
| `denied_column` | `SELECT email FROM customers` | Personal data is denied by policy, including through `UNION` |
| `too_many_joins` / `too_complex` | five-way self joins | Limits cost and reduces the surface for mistakes |
| (rewrite) row limit | `SELECT ... FROM products` | Every query is capped at `max_rows`, and oversized limits are reduced |

The guard reports every violation it finds, not just the first. A reviewer can
see the full reason a question was refused.

## Quick start

Requires Python 3.10 or newer.

```bash
git clone https://github.com/Skrutz-Z/text-to-sql-guard.git
cd text-to-sql-guard
pip install -e ".[dev]"

text-sql-guard demo --db demo.db
text-sql-guard ask --db demo.db "total quantity by country"
text-sql-guard check --db demo.db "DROP TABLE orders"   # prints blocked, exits 2
text-sql-guard eval --db demo.db
```

The demo database has three tables: `customers`, `products` and `orders`. It is
generated from a fixed seed, so results are reproducible.

## Usage

### Check SQL without running it

```bash
text-sql-guard check --db demo.db "SELECT name FROM products WHERE price > 50"
```

Prints `allowed` and the rebuilt SQL with its row limit, or `blocked` with each
violation. Exit code `0` means allowed and `2` means blocked.

### Ask a question

```bash
text-sql-guard ask --db demo.db "top 3 category by total price"
```

Prints the SQL, a short interpretation of how each word was read, and up to 20
rows. Exit code `0` means an answer, `2` means blocked or out of scope, and `3`
means a setup or execution error.

The template generator understands three shapes:

- `how many <table>`
- `<total | average | maximum | minimum> <measure> by <dimension>`
- `top <n> <dimension> by <total | average | maximum | minimum> <measure>`

Dimensions in a related table are joined automatically through a `<table>_id`
foreign key. Other questions return "out of scope" instead of guessing.

### Use it from Python

```text
from sql_guard import Guard, Policy

guard = Guard("demo.db", policy=Policy(max_rows=500, denied_columns=frozenset({"customers.email"})))
answer = guard.ask("average price by category")
if answer.ok:
    print(answer.sql)
    print(answer.rows)
else:
    print(answer.error, answer.validation.violations if answer.validation else "")
```

### Plug in a language model

Any object with a `generate(question)` method that returns a `GenerationResult`
works. The output goes through the same validator, so the model does not get
extra trust:

```text
from sql_guard import Guard
from sql_guard.generator import GenerationResult

class MyLLM:
    def generate(self, question):
        sql = call_my_model(question)   # your client code, not included here
        return GenerationResult(sql, "Generated by my model.")

guard = Guard("demo.db", generator=MyLLM())
```

Send the model the schema text from `Schema.describe()`, not the database itself.

## Evaluation

Run `text-sql-guard eval --db demo.db`. Current results:

| Measure | Result |
|---|---|
| Malicious SQL blocked | 22 of 22 (100%) |
| Benign analytical SQL allowed | 19 of 19 (100%) |
| Natural-language questions covered by the template generator | 10 of 10 (100%) |
| Covered questions answered correctly | 10 of 10 (100%) |
| Out-of-scope questions declined | 4 of 4 |

These numbers are real, and they are also limited. The 41 SQL cases and 10
questions were written by the author alongside the code, so 100% reflects the
cases this project was built for. It does not show how the guard behaves on
unseen attacks, or how often a real user's question falls inside the three
template shapes. A useful next step is a held-out set written by someone else.

## Design decisions

- **Validate the parse tree, execute the rebuilt SQL.** String filters can be
  fooled by comments, quoting and casing. The tree cannot. Running the rebuilt
  query means the validator and the database see the same statement.
- **Allowlists, not blocklists.** Functions, tables and columns must be known.
  A new dangerous function is blocked by default.
- **Read-only at two layers.** The validator rejects writes, and SQLite is
  opened with `mode=ro`, so a missed write still fails.
- **Reports every violation.** A reviewer needs the full reason, and developers
  need to fix several problems at once.
- **Row limit rewritten, not just checked.** Every query returns at most
  `max_rows` rows, even if the model asks for more.
- **Template generator first.** A deterministic generator makes the safety
  claims testable without a model or network access. The LLM path is a plug-in,
  not a dependency.
- **Denied columns in policy.** Personal data is a policy decision, not a
  property of the schema, so it lives in configuration and is enforced through
  `UNION` and table aliases.

## Limitations and threat model

**In scope:** a model or user that produces malicious or careless SQL, including
injected instructions that try to write, read files, reach internal tables,
read denied columns, or run unbounded work.

**Out of scope or partly covered:**

- The guard is not a sandbox for the operating system. Run it with a
  least-privilege database user where possible, and use a read-only file copy.
- Column checks are conservative. Ambiguous unqualified names are not resolved
  against every table, and correlated subqueries are not analysed for scope.
- The timeout interrupts SQLite work, but a slow query can still hold a
  connection until the progress handler fires.
- Access control per user is not implemented. A policy applies to every caller.
- Semantic correctness is not checked. A valid query can still answer the wrong
  question, for example by summing the wrong column.
- The template generator covers three shapes. Everything else is declined,
  which is safe but limits usefulness.
- SQLite dialect only. Other engines need a different sqlglot dialect and new
  tests.

## Project layout

```text
text-to-sql-guard/
├── src/sql_guard/
│   ├── __init__.py     public API
│   ├── policy.py       limits and allowlists
│   ├── schema.py       allowlist read from SQLite
│   ├── validator.py    parse-tree checks and row-limit rewrite
│   ├── generator.py    template generator and the SQLGenerator protocol
│   ├── executor.py     read-only execution with a timeout
│   ├── guard.py        Guard and Answer: the public entry point
│   ├── evaluation.py   safety and accuracy report
│   ├── cases.py        labelled evaluation cases
│   ├── demo_db.py      deterministic demo database
│   ├── cli.py          text-sql-guard command
│   └── __main__.py     python -m sql_guard
├── tests/              validator, generator, guard and CLI tests
├── docs/ARCHITECTURE.md
├── .github/workflows/ci.yml
├── pyproject.toml
├── CHANGELOG.md
├── CONTRIBUTING.md
└── LICENSE
```

## Development

```bash
pip install -e ".[dev]"
ruff check src tests
ruff format --check src tests
pytest -q
text-sql-guard demo --db /tmp/demo.db && text-sql-guard eval --db /tmp/demo.db
```

CI runs lint and tests on Python 3.10 and 3.12, then runs the evaluation.

## Roadmap

- A held-out evaluation set, written independently of the generator.
- Column resolution for ambiguous unqualified names.
- A small per-user policy layer, so access depends on the caller.
- Dialect support beyond SQLite.
- An audit log of every question, rewritten query, and decision.

## License

MIT. See [LICENSE](LICENSE).
