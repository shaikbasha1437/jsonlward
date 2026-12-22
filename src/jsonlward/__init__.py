"""jsonlward: validate JSON Lines files for syntax, encoding and record consistency issues."""

from __future__ import annotations

__version__ = "0.1.0"

from .rules import RULES, rule_list
from .validate import InputError, Options, load_schema, validate_bytes, validate_text

__all__ = [
    "InputError",
    "Options",
    "RULES",
    "__version__",
    "load_schema",
    "rule_list",
    "validate_bytes",
    "validate_text",
]
