# Contributing

Contributions that add safety tests or harder evaluation cases are especially
welcome.

## Setup

```bash
pip install -e ".[dev]"
```

## Before opening a pull request

```bash
ruff check src tests
ruff format --check src tests
pytest -q
text-sql-guard demo --db /tmp/demo.db && text-sql-guard eval --db /tmp/demo.db
```

## Guidelines

- Every new validator rule needs a blocked example and an allowed near-miss.
- Add new attack patterns to `SAFETY_CASES` in `cases.py`, with the expected
  result. Do not weaken an existing expectation without a written reason.
- Keep `validate` free of database access. It should depend only on the schema
  and the policy.
- Update `docs/ARCHITECTURE.md` when you change the request lifecycle or add a
  rule to the threat model.
- Add a line to `CHANGELOG.md` under "Unreleased".
