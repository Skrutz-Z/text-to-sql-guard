"""Validate and run natural-language-generated SQL safely."""

from sql_guard.executor import ExecutionError, execute_readonly
from sql_guard.guard import Answer, Guard
from sql_guard.policy import Policy
from sql_guard.schema import Schema
from sql_guard.validator import ValidationResult, Violation, validate

__all__ = [
    "Answer",
    "ExecutionError",
    "Guard",
    "Policy",
    "Schema",
    "ValidationResult",
    "Violation",
    "execute_readonly",
    "validate",
]
__version__ = "0.1.0"
