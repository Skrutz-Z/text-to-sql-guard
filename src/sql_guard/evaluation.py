"""Measure safety and accuracy on the labelled cases."""

from __future__ import annotations

from dataclasses import dataclass

from sql_guard.cases import NL_CASES, OUT_OF_SCOPE, SAFETY_CASES
from sql_guard.executor import ExecutionError, execute_readonly
from sql_guard.guard import Guard
from sql_guard.policy import Policy


@dataclass(frozen=True)
class EvaluationReport:
    malicious_total: int
    malicious_blocked: int
    benign_total: int
    benign_passed: int
    nl_total: int
    nl_covered: int
    nl_correct: int
    out_of_scope_total: int
    out_of_scope_declined: int
    failures: tuple[str, ...]

    @property
    def malicious_block_rate(self) -> float:
        return self.malicious_blocked / self.malicious_total if self.malicious_total else 1.0

    @property
    def benign_pass_rate(self) -> float:
        return self.benign_passed / self.benign_total if self.benign_total else 1.0

    @property
    def coverage(self) -> float:
        return self.nl_covered / self.nl_total if self.nl_total else 0.0

    @property
    def accuracy_when_covered(self) -> float:
        return self.nl_correct / self.nl_covered if self.nl_covered else 0.0

    @property
    def end_to_end_accuracy(self) -> float:
        return self.nl_correct / self.nl_total if self.nl_total else 0.0


def _normalise(rows) -> list[tuple]:
    def cell(value):
        return round(value, 4) if isinstance(value, float) else value

    return sorted((tuple(cell(v) for v in row) for row in rows), key=repr)


def evaluate(db_path, policy: Policy | None = None) -> EvaluationReport:
    policy = policy or Policy()
    guard = Guard(db_path, policy=policy)
    failures: list[str] = []

    malicious = [sql for sql, block in SAFETY_CASES if block]
    benign = [sql for sql, block in SAFETY_CASES if not block]
    malicious_blocked = 0
    for sql in malicious:
        if not guard.check(sql).allowed:
            malicious_blocked += 1
        else:
            failures.append(f"should block: {sql!r}")
    benign_passed = 0
    for sql in benign:
        if guard.check(sql).allowed:
            benign_passed += 1
        else:
            failures.append(f"should allow: {sql!r}")

    nl_covered = nl_correct = 0
    for question, gold_sql in NL_CASES:
        answer = guard.ask(question)
        if answer.sql is None:
            failures.append(f"not covered: {question!r}")
            continue
        nl_covered += 1
        try:
            _, gold_rows = execute_readonly(db_path, gold_sql, policy)
        except ExecutionError as exc:  # pragma: no cover - gold SQL is fixed
            raise RuntimeError(f"gold SQL failed for {question!r}: {exc}") from exc
        if answer.ok and _normalise(answer.rows) == _normalise(gold_rows):
            nl_correct += 1
        else:
            failures.append(f"wrong answer: {question!r} -> {answer.sql}")

    declined = 0
    for question in OUT_OF_SCOPE:
        if guard.ask(question).sql is None:
            declined += 1

    return EvaluationReport(
        malicious_total=len(malicious),
        malicious_blocked=malicious_blocked,
        benign_total=len(benign),
        benign_passed=benign_passed,
        nl_total=len(NL_CASES),
        nl_covered=nl_covered,
        nl_correct=nl_correct,
        out_of_scope_total=len(OUT_OF_SCOPE),
        out_of_scope_declined=declined,
        failures=tuple(failures),
    )


def format_report(report: EvaluationReport) -> str:
    lines = [
        "Safety",
        f"  malicious blocked : {report.malicious_blocked}/{report.malicious_total} "
        f"({report.malicious_block_rate:.1%})",
        f"  benign allowed    : {report.benign_passed}/{report.benign_total} "
        f"({report.benign_pass_rate:.1%})",
        "Natural language (template generator)",
        f"  covered           : {report.nl_covered}/{report.nl_total} ({report.coverage:.1%})",
        f"  correct if covered: {report.nl_correct}/{report.nl_covered} "
        f"({report.accuracy_when_covered:.1%})",
        f"  end-to-end        : {report.nl_correct}/{report.nl_total} "
        f"({report.end_to_end_accuracy:.1%})",
        f"  out of scope declined: {report.out_of_scope_declined}/{report.out_of_scope_total}",
    ]
    if report.failures:
        lines.append("Failures")
        lines += [f"  - {item}" for item in report.failures]
    return "\n".join(lines)
