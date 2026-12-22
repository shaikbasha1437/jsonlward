# Changelog

## 0.1.0 (2026-12-22)

First version.

- Validates a JSON Lines file (.jsonl, .ndjson, .jsonlines, .ldjson), a directory of such files, or stdin. No runtime dependencies.
- Splits lines on LF, CRLF and CR only, decodes UTF-8 itself, and records the line and column of every finding.
- 16 rules (5 error, 7 warning, 4 info) across encoding, format, syntax, records and schema: invalid UTF-8, a UTF-8 BOM, mixed line endings, blank lines, malformed JSON, NaN and Infinity, duplicate keys, non-object records, duplicate IDs, missing and unexpected fields, inconsistent types, null values, and checks against an optional schema.
- Options: `--id-field`, `--schema` (a small JSON Schema subset), `--non-object auto|always|never` and `--ignore`.
- Text, JSON, Markdown and SARIF reports, with `--fail-on error|warning|none`.
- Commands: `validate`, `rules` and `demo`.
