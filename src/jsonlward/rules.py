"""Rule catalog for jsonlward."""

from __future__ import annotations

from typing import Any

SEVERITIES = ("error", "warning", "info")
SEV_ORDER = {"error": 0, "warning": 1, "info": 2}

# id, severity, category, description, fix
_RULES: list[tuple[str, str, str, str, str]] = [
    (
        "invalid-utf8",
        "error",
        "encoding",
        "The file contains bytes that are not valid UTF-8.",
        "Save the file as UTF-8. Each run of invalid bytes is replaced for parsing, so other "
        "findings on the same line may be side effects.",
    ),
    (
        "utf8-bom",
        "warning",
        "encoding",
        "The file starts with a UTF-8 byte order mark (BOM).",
        "Save the file as UTF-8 without a BOM; some readers treat the BOM as part of the first "
        "record.",
    ),
    (
        "mixed-line-endings",
        "info",
        "format",
        "The file mixes LF, CRLF or CR line endings.",
        "Use one line ending, usually LF, for every line.",
    ),
    (
        "blank-line",
        "info",
        "format",
        "A blank or whitespace-only line appears in the file.",
        "Remove the blank line; each line should hold exactly one JSON value.",
    ),
    (
        "malformed-json",
        "error",
        "syntax",
        "A line is not valid JSON.",
        "Fix the JSON on this line. Common causes are trailing commas, single quotes, unquoted "
        "keys, a missing closing bracket, or more than one value on the line.",
    ),
    (
        "non-standard-constant",
        "warning",
        "syntax",
        "A line uses NaN, Infinity or -Infinity, which Python accepts but standard JSON does not.",
        "Replace the constant with null or a quoted string; many JSON parsers reject it.",
    ),
    (
        "duplicate-key",
        "warning",
        "syntax",
        "A JSON object repeats the same key; parsers keep only one of the values.",
        "Remove or rename the repeated key so each key appears once in the object.",
    ),
    (
        "non-object-record",
        "warning",
        "schema",
        "A line is valid JSON but not an object, while most records in the file are objects.",
        "Wrap the value in an object, or remove the line if it does not belong in this file.",
    ),
    (
        "duplicate-id",
        "error",
        "records",
        "Two or more records share the same value in the ID field.",
        "Give every record a unique ID, or merge the duplicate records.",
    ),
    (
        "missing-field",
        "warning",
        "schema",
        "A record lacks a field that most object records in the file have.",
        "Add the field (use null if the value is unknown), or drop it from every record.",
    ),
    (
        "unexpected-field",
        "info",
        "schema",
        "A record has a field that only a minority of object records in the file have.",
        "Check whether the field is intended; add it to every record or remove it.",
    ),
    (
        "inconsistent-type",
        "warning",
        "schema",
        "A field has a different JSON type than it has in most other records.",
        "Use one type for the field in every record, for example always a number or always a "
        "string.",
    ),
    (
        "null-value",
        "info",
        "schema",
        "A field is null in some records and non-null in others.",
        "Confirm that null is intended, or use the field's usual type.",
    ),
    (
        "schema-missing-required",
        "error",
        "schema",
        "A record lacks a field that the schema lists as required.",
        "Add the required field to the record, or change the schema.",
    ),
    (
        "schema-type-mismatch",
        "error",
        "schema",
        "A field's value does not match the type declared in the schema.",
        "Change the value to the declared type, or change the schema.",
    ),
    (
        "schema-unknown-field",
        "warning",
        "schema",
        "A record has a field the schema does not declare, and the schema sets "
        "additionalProperties to false.",
        "Remove the field, or declare it in the schema.",
    ),
]

RULES: dict[str, dict[str, str]] = {
    r[0]: {"id": r[0], "severity": r[1], "category": r[2], "description": r[3], "fix": r[4]}
    for r in _RULES
}


def rule_list() -> list[dict[str, Any]]:
    """The catalog as a list of dicts, in catalog order."""
    return [dict(RULES[k]) for k in RULES]
