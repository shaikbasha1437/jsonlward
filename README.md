# jsonlward

jsonlward validates JSON Lines files (`.jsonl`, `.ndjson`): files with one JSON value per line. It is a Python library and command-line tool with no runtime dependencies. Every finding has a stable rule id, a severity, a category, a line and column, an explanation and a suggested fix.

It reports malformed JSON lines with the parser's message and column, invalid UTF-8, a UTF-8 byte order mark, mixed line endings, blank lines, `NaN` and `Infinity`, duplicate keys inside an object, records that are not objects, duplicate record IDs, fields missing from some records, unexpected extra fields, fields whose type changes between records, and null values in fields that are otherwise non-null. An optional `--schema` file checks required fields, field types and undeclared fields.

## Install

[![PyPI](https://img.shields.io/pypi/v/jsonlward)](https://pypi.org/project/jsonlward/)
[![CI](https://github.com/shaikbasha1437/jsonlward/actions/workflows/ci.yml/badge.svg)](https://github.com/shaikbasha1437/jsonlward/actions/workflows/ci.yml)

Install from PyPI:

```bash
pip install jsonlward
```

Or install from GitHub:

```bash
pip install "jsonlward @ git+https://github.com/shaikbasha1437/jsonlward.git"
```

Python 3.11 or newer is required. There are no runtime dependencies.

## Command line

```bash
jsonlward validate events.jsonl               # one file
jsonlward validate data/                      # .jsonl, .ndjson, .jsonlines and .ldjson files in a directory
cat events.jsonl | jsonlward validate -       # stdin
jsonlward validate events.jsonl --id-field event_id
jsonlward validate events.jsonl --schema schema.json
jsonlward validate events.jsonl --non-object always
jsonlward validate events.jsonl --markdown --fail-on warning
jsonlward validate events.jsonl --json
jsonlward validate events.jsonl --sarif -o jsonlward.sarif
jsonlward validate events.jsonl --ignore blank-line,null-value
jsonlward rules                               # list the rule catalog
jsonlward demo                                # validate the bundled sample with planted issues
jsonlward demo --clean                        # validate the bundled clean sample
```

A directory is searched recursively for `*.jsonl`, `*.ndjson`, `*.jsonlines` and `*.ldjson` (skipping `.git`, `node_modules` and virtualenvs). Each file is checked on its own, so field and type comparisons never cross files.

Exit codes: `0` when the gate passes, `1` when a finding at or above `--fail-on` exists (`error` by default; `warning` also fails on warnings, `none` never fails), and `2` for bad input such as a missing path, an unknown rule id or an invalid schema.

### Example output

`jsonlward demo` prints the following on Python 3.13. On Python 3.11 and 3.12 the `malformed-json` message and column can differ slightly, because those versions word some JSON syntax errors differently (for the trailing comma on line 12 they report column 122 instead of 121):

```text
samples/planted.jsonl
       1:1  WARNING  utf8-bom  [encoding]
                     The file starts with a UTF-8 byte order mark (EF BB BF).
                     Fix: Save the file as UTF-8 without a BOM; some readers treat the BOM as part of the first record.
       3:1  INFO     blank-line  [format]
                     Blank line.
                     Fix: Remove the blank line; each line should hold exactly one JSON value.
       5:1  WARNING  inconsistent-type  [schema]
                     Field "orders" is string here; across the file it is number 10, string 1.
                     Fix: Use one type for the field in every record, for example always a number or always a string.
     5:115  INFO     mixed-line-endings  [format]
                     Line endings are mixed (LF 14, CRLF 1); the first CRLF ending is here.
                     Fix: Use one line ending, usually LF, for every line.
       6:1  ERROR    duplicate-id  [records]
                     id 2 is already used on line 2.
                     Fix: Give every record a unique ID, or merge the duplicate records.
       7:1  WARNING  missing-field  [schema]
                     Missing field "email" (in 10 of 11 records).
                     Fix: Add the field (use null if the value is unknown), or drop it from every record.
       8:1  INFO     unexpected-field  [schema]
                     Field "loyalty_tier" appears in only 1 of 11 records.
                     Fix: Check whether the field is intended; add it to every record or remove it.
       9:1  WARNING  duplicate-key  [syntax]
                     Key "name" appears more than once.
                     Fix: Remove or rename the repeated key so each key appears once in the object.
    10:116  WARNING  non-standard-constant  [syntax]
                     Non-standard JSON constant NaN.
                     Fix: Replace the constant with null or a quoted string; many JSON parsers reject it.
      11:1  WARNING  non-object-record  [schema]
                     Record is a JSON array, but 11 of 12 records are objects.
                     Fix: Wrap the value in an object, or remove the line if it does not belong in this file.
    12:121  ERROR    malformed-json  [syntax]
                     Invalid JSON: Illegal trailing comma before end of object (column 121).
                     Fix: Fix the JSON on this line. Common causes are trailing commas, single quotes, unquoted keys, a missing closing bracket, or more than one value on the line.
      14:1  INFO     null-value  [schema]
                     Field "note" is null here but string in other records.
                     Fix: Confirm that null is intended, or use the field's usual type.
      15:1  ERROR    invalid-utf8  [encoding]
                     Invalid UTF-8 byte FF (invalid start byte).
                     Fix: Save the file as UTF-8. Each run of invalid bytes is replaced for parsing, so other findings on the same line may be side effects.

Summary: 3 error, 6 warning, 4 info in 1 file, 12 records (0 suppressed)
Result: FAIL (fail-on error)
```

`jsonlward demo --clean` reports `No issues found.` and exits with 0.

## Schema files

`--schema` takes a small JSON Schema subset, with these keywords only:

```json
{
  "type": "object",
  "required": ["id", "email"],
  "properties": {
    "id": { "type": "integer" },
    "email": { "type": "string" },
    "note": { "type": ["string", "null"] }
  },
  "additionalProperties": false
}
```

Supported types are `string`, `number`, `integer`, `boolean`, `object`, `array` and `null`; `number` also accepts integers. Schema checks apply to records that are objects. Any other keyword is rejected with exit code 2.

## Library

```python
from jsonlward import Options, validate_bytes

with open("events.jsonl", "rb") as fh:
    result = validate_bytes(fh.read(), "events.jsonl", Options(id_field="event_id"))

for finding in result["findings"]:
    print(finding["line"], finding["severity"], finding["rule"], finding["message"])
```

`validate_text(text, path, options)` does the same for a string. `Options` has `id_field`, `ignore` (a set of rule ids), `non_object` and `schema` (a dict already checked by `load_schema`).

## GitHub Actions

Copy [`examples/github-actions.yml`](examples/github-actions.yml) into `.github/workflows/`. It installs jsonlward from PyPI, writes a Markdown summary, and uploads a SARIF report.

## Rules

| Rule | Severity | Category | Description |
| --- | --- | --- | --- |
| invalid-utf8 | error | encoding | The file contains bytes that are not valid UTF-8. |
| utf8-bom | warning | encoding | The file starts with a UTF-8 byte order mark (BOM). |
| mixed-line-endings | info | format | The file mixes LF, CRLF or CR line endings. |
| blank-line | info | format | A blank or whitespace-only line appears in the file. |
| malformed-json | error | syntax | A line is not valid JSON. |
| non-standard-constant | warning | syntax | A line uses NaN, Infinity or -Infinity, which Python accepts but standard JSON does not. |
| duplicate-key | warning | syntax | A JSON object repeats the same key; parsers keep only one of the values. |
| non-object-record | warning | schema | A line is valid JSON but not an object, while most records in the file are objects. |
| duplicate-id | error | records | Two or more records share the same value in the ID field. |
| missing-field | warning | schema | A record lacks a field that most object records in the file have. |
| unexpected-field | info | schema | A record has a field that only a minority of object records in the file have. |
| inconsistent-type | warning | schema | A field has a different JSON type than it has in most other records. |
| null-value | info | schema | A field is null in some records and non-null in others. |
| schema-missing-required | error | schema | A record lacks a field that the schema lists as required. |
| schema-type-mismatch | error | schema | A field's value does not match the type declared in the schema. |
| schema-unknown-field | warning | schema | A record has a field the schema does not declare, and the schema sets additionalProperties to false. |

## How the consistency checks decide

- **Common and rare fields.** A field is common when more than half of the object records have it; a record without a common field gets `missing-field`. A field is rare when fewer than half of the object records have it; a record with a rare field gets `unexpected-field`. A field in exactly half the records is neither.
- **Types.** Integers and floats count as one `number` type. For each field, the most common non-null type is the expected one, and records with another type get `inconsistent-type`. When types tie, every record with that field is reported. Nulls are reported separately as `null-value`.
- **Non-object records.** With `--non-object auto` (the default), non-object records are reported only when more than half of the parsed records are objects, so a file of JSON arrays is not flooded with warnings.
- **Duplicate IDs.** The ID field defaults to `id` and is checked only in records that have it. Numbers compare by value (`1` and `1.0` are the same ID), but the string `"1"` is different. Null, object and array IDs are not compared.
- These comparisons need at least two object records.

## Limits

- Consistency checks are heuristics based on the majority of records in one file. If most records share the same mistake, the minority that is correct may be reported instead.
- Fields are compared at the top level only; nested objects are not compared field by field, although duplicate keys are found at any depth.
- The schema support is a small subset: no nested schemas, patterns, enums, ranges or `$ref`.
- Inline suppression comments are not possible in JSON Lines, so suppression is by rule with `--ignore`.
- Lines are split on LF, CRLF and CR only. Other Unicode line separators inside a string stay part of the line.
- A line with invalid UTF-8 is reported for the encoding error and is not parsed further.
- It does not rewrite files, and it loads each file into memory.

## Development

```bash
python -m pip install -e ".[test]"
ruff check src tests
ruff format --check src tests
python -m pytest --cov --cov-report=term-missing
```

## License

MIT
