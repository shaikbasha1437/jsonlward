"""Validate JSON Lines data: one JSON value per line."""

from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .rules import RULES, SEV_ORDER

BOM = b"\xef\xbb\xbf"
SCHEMA_TYPES = ("string", "number", "integer", "boolean", "object", "array", "null")
NON_OBJECT = ("auto", "always", "never")


class InputError(Exception):
    """Bad input, such as an unreadable file or an invalid schema."""


@dataclass
class Options:
    """Validation options shared by the library and the command line."""

    id_field: str = "id"
    ignore: set[str] = field(default_factory=set)
    non_object: str = "auto"
    schema: dict[str, Any] | None = None


def _short(value: Any, limit: int = 40) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number" if math.isfinite(value) else "non-standard number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def _family(t: str) -> str:
    return "number" if t in ("integer", "number", "non-standard number") else t


def load_schema(data: Any) -> dict[str, Any]:
    """Check a schema document (a small JSON Schema subset) and return it."""
    if not isinstance(data, dict):
        raise InputError("schema must be a JSON object")
    allowed = {"type", "required", "properties", "additionalProperties"}
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise InputError(f"schema uses unsupported keyword(s): {', '.join(unknown)}")
    if data.get("type", "object") != "object":
        raise InputError('schema "type" must be "object"')
    req = data.get("required", [])
    if not isinstance(req, list) or not all(isinstance(x, str) for x in req):
        raise InputError('schema "required" must be a list of field names')
    props = data.get("properties", {})
    if not isinstance(props, dict):
        raise InputError('schema "properties" must be an object')
    for name, spec in props.items():
        if not isinstance(spec, dict) or set(spec) - {"type"}:
            raise InputError(f'schema property {name!r} must be an object with only "type"')
        t = spec.get("type")
        types = t if isinstance(t, list) else [t]
        if not types or not all(isinstance(x, str) and x in SCHEMA_TYPES for x in types):
            raise InputError(
                f'schema property {name!r} needs a "type" of ' + ", ".join(SCHEMA_TYPES)
            )
    if not isinstance(data.get("additionalProperties", True), bool):
        raise InputError('schema "additionalProperties" must be true or false')
    return data


def _type_ok(value: Any, declared: Any) -> bool:
    types = declared if isinstance(declared, list) else [declared]
    actual = json_type(value)
    for t in types:
        if t == actual or (t == "number" and actual == "integer"):
            return True
    return False


def _split_lines(text: str) -> list[tuple[str, str]]:
    """Split on LF, CRLF and CR only; return (content, ending) pairs."""
    lines: list[tuple[str, str]] = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "\n" or c == "\r":
            end = "\r\n" if c == "\r" and i + 1 < n and text[i + 1] == "\n" else c
            lines.append((text[start:i], end))
            i += len(end)
            start = i
        else:
            i += 1
    if start < n:
        lines.append((text[start:], ""))
    return lines


def _finding(rule: str, line: int, column: int, message: str) -> dict[str, Any]:
    r = RULES[rule]
    return {
        "rule": rule,
        "severity": r["severity"],
        "category": r["category"],
        "line": line,
        "column": column,
        "message": message,
        "fix": r["fix"],
    }


def _collect_dups(value: Any, path: str, out: list[tuple[str, str]]) -> None:
    if isinstance(value, _Obj):
        for k in value.duplicates:
            out.append((path, k))
        for k, v in value.items():
            _collect_dups(v, f"{path}.{k}" if path else k, out)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _collect_dups(v, f"{path}[{i}]", out)


class _Obj(dict):
    duplicates: list[str]


def _pairs_hook(pairs: list[tuple[str, Any]]) -> _Obj:
    obj = _Obj()
    obj.duplicates = []
    for k, v in pairs:
        if k in obj and k not in obj.duplicates:
            obj.duplicates.append(k)
        obj[k] = v
    return obj


def _decode(data: bytes, findings: list[dict], bad_lines: set[int]) -> str:
    """Decode UTF-8, recording the BOM and each run of invalid bytes."""
    if data.startswith(BOM):
        findings.append(
            _finding("utf8-bom", 1, 1, "The file starts with a UTF-8 byte order mark (EF BB BF).")
        )
        data = data[len(BOM) :]
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    chunks: list[str] = []
    pos = 0
    line = 1
    line_chars = 0  # characters decoded so far on the current line
    while pos < len(data):
        try:
            chunks.append(data[pos:].decode("utf-8"))
            break
        except UnicodeDecodeError as exc:
            good = data[pos : pos + exc.start].decode("utf-8")
            chunks.append(good)
            newlines = good.count("\n")
            if newlines:
                line += newlines
                line_chars = len(good) - good.rfind("\n") - 1
            else:
                line_chars += len(good)
            bad_start = pos + exc.start
            bad_end = pos + exc.end
            reason = exc.reason
            # Extend the run over following bytes that cannot start or continue valid text.
            while bad_end < len(data):
                try:
                    data[bad_end:].decode("utf-8")
                    break
                except UnicodeDecodeError as nxt:
                    if nxt.start != 0:
                        break
                    bad_end += max(nxt.end, 1)
                    if nxt.reason == "unexpected end of data":
                        bad_end = len(data)
                        reason = nxt.reason
                        break
            bad = data[bad_start:bad_end]
            col = line_chars + 1
            findings.append(
                _finding(
                    "invalid-utf8",
                    line,
                    col,
                    f"Invalid UTF-8 byte{'s' if len(bad) > 1 else ''} "
                    + " ".join(f"{b:02X}" for b in bad[:8])
                    + (" ..." if len(bad) > 8 else "")
                    + f" ({reason}).",
                )
            )
            bad_lines.add(line)
            chunks.append("\ufffd")
            line_chars += 1
            pos = bad_end
    return "".join(chunks)


def validate_bytes(data: bytes, path: str = "<stdin>", options: Options | None = None) -> dict:
    """Validate JSON Lines bytes and return a per-file result dict."""
    opts = options or Options()
    findings: list[dict] = []
    bad_lines: set[int] = set()
    text = _decode(data, findings, bad_lines)
    lines = _split_lines(text)

    endings = Counter(end for _, end in lines if end)
    if len(endings) > 1:
        names = {"\n": "LF", "\r\n": "CRLF", "\r": "CR"}
        detail = ", ".join(f"{names[k]} {v}" for k, v in sorted(endings.items()))
        minority = min(endings, key=lambda k: (endings[k], k))
        first = next(i for i, (_, end) in enumerate(lines, 1) if end == minority)
        findings.append(
            _finding(
                "mixed-line-endings",
                first,
                len(lines[first - 1][0]) + 1,
                f"Line endings are mixed ({detail}); the first {names[minority]} ending is here.",
            )
        )

    records: list[tuple[int, Any]] = []
    constants: list[tuple[int, str]] = []

    def constant_hook(name: str) -> float:
        constants.append((0, name))
        return {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf}[name]

    decoder = json.JSONDecoder(object_pairs_hook=_pairs_hook, parse_constant=constant_hook)
    for lineno, (content, _) in enumerate(lines, 1):
        if lineno in bad_lines:
            continue
        if not content.strip():
            findings.append(_finding("blank-line", lineno, 1, "Blank line."))
            continue
        constants.clear()
        try:
            value, end = decoder.raw_decode(content.lstrip())
            offset = len(content) - len(content.lstrip())
            rest = content[offset + end :]
            if rest.strip():
                col = offset + end + (len(rest) - len(rest.lstrip())) + 1
                findings.append(
                    _finding(
                        "malformed-json",
                        lineno,
                        col,
                        "Extra data after the JSON value: a line must hold exactly one value.",
                    )
                )
                continue
        except json.JSONDecodeError as exc:
            lead = len(content) - len(content.lstrip())
            findings.append(
                _finding(
                    "malformed-json",
                    lineno,
                    lead + exc.colno,
                    f"Invalid JSON: {exc.msg} (column {lead + exc.colno}).",
                )
            )
            continue
        except RecursionError:
            findings.append(
                _finding("malformed-json", lineno, 1, "Invalid JSON: nesting too deep.")
            )
            continue
        for _, name in constants:
            findings.append(
                _finding(
                    "non-standard-constant",
                    lineno,
                    content.find(name) + 1 if name in content else 1,
                    f"Non-standard JSON constant {name}.",
                )
            )
        dups: list[tuple[str, str]] = []
        try:
            _collect_dups(value, "", dups)
        except RecursionError:
            findings.append(
                _finding("malformed-json", lineno, 1, "Invalid JSON: nesting too deep.")
            )
            continue
        for where, key in dups:
            loc = f" in {where}" if where else ""
            findings.append(
                _finding(
                    "duplicate-key", lineno, 1, f"Key {_short(key)} appears more than once{loc}."
                )
            )
        records.append((lineno, value))

    objects = [(n, v) for n, v in records if isinstance(v, dict)]
    check_non_object = opts.non_object == "always" or (
        opts.non_object == "auto" and records and len(objects) * 2 > len(records)
    )
    if check_non_object:
        for n, v in records:
            if not isinstance(v, dict):
                findings.append(
                    _finding(
                        "non-object-record",
                        n,
                        1,
                        f"Record is a JSON {json_type(v)}, but {len(objects)} of "
                        f"{_plural(len(records), 'record')} are objects."
                        if opts.non_object == "auto"
                        else f"Record is a JSON {json_type(v)}, not an object.",
                    )
                )

    _check_ids(objects, opts.id_field, findings)
    _check_fields(objects, findings)
    if opts.schema is not None:
        _check_schema(objects, opts.schema, findings)

    findings.sort(
        key=lambda x: (x["line"], SEV_ORDER[x["severity"]], x["rule"], x["column"], x["message"])
    )
    active = [f for f in findings if f["rule"] not in opts.ignore]
    suppressed = [dict(f, suppressed_by="--ignore") for f in findings if f["rule"] in opts.ignore]
    return {
        "path": path,
        "records": len(records),
        "findings": active,
        "suppressed": suppressed,
    }


def _check_ids(objects: list[tuple[int, dict]], id_field: str, findings: list[dict]) -> None:
    seen: dict[str, int] = {}
    for n, obj in objects:
        if id_field not in obj:
            continue
        value = obj[id_field]
        if value is None or isinstance(value, (dict, list)):
            continue
        if isinstance(value, float) and not math.isfinite(value):
            continue
        kind = json_type(value)
        if kind in ("integer", "number"):
            if isinstance(value, float):
                if not math.isfinite(value):
                    continue
                if value.is_integer():
                    value = int(value)
            key = json.dumps(["number", value])
        else:
            key = json.dumps([kind, value])
        if key in seen:
            findings.append(
                _finding(
                    "duplicate-id",
                    n,
                    1,
                    f"{id_field} {_short(value)} is already used on line {seen[key]}.",
                )
            )
        else:
            seen[key] = n


def _check_fields(objects: list[tuple[int, dict]], findings: list[dict]) -> None:
    total = len(objects)
    if total < 2:
        return
    counts: Counter[str] = Counter()
    for _, obj in objects:
        counts.update(obj.keys())
    common = {k for k, c in counts.items() if c * 2 > total}
    rare = {k for k, c in counts.items() if c * 2 < total}
    for n, obj in objects:
        missing = sorted(common - obj.keys())
        if missing:
            findings.append(
                _finding(
                    "missing-field",
                    n,
                    1,
                    "Missing field"
                    + ("s " if len(missing) > 1 else " ")
                    + ", ".join(f"{_short(k)} (in {counts[k]} of {total} records)" for k in missing)
                    + ".",
                )
            )
        for k in sorted(rare & obj.keys()):
            findings.append(
                _finding(
                    "unexpected-field",
                    n,
                    1,
                    f"Field {_short(k)} appears in only {counts[k]} of {total} records.",
                )
            )

    types: dict[str, Counter[str]] = {}
    for _, obj in objects:
        for k, v in obj.items():
            t = json_type(v)
            if t == "null":
                continue
            types.setdefault(k, Counter())[_family(t)] += 1
    for n, obj in objects:
        for k in sorted(obj.keys()):
            v = obj[k]
            t = json_type(v)
            if t == "null":
                if types.get(k):
                    findings.append(
                        _finding(
                            "null-value",
                            n,
                            1,
                            f"Field {_short(k)} is null here but {types[k].most_common(1)[0][0]} "
                            "in other records.",
                        )
                    )
                continue
            seen = types.get(k)
            if not seen or len(seen) < 2:
                continue
            top, top_count = seen.most_common(1)[0]
            fam = _family(t)
            if fam != top or top_count * 2 <= sum(seen.values()) and _is_tie(seen, top_count):
                others = ", ".join(f"{name} {c}" for name, c in sorted(seen.items()))
                findings.append(
                    _finding(
                        "inconsistent-type",
                        n,
                        1,
                        f"Field {_short(k)} is {t} here; across the file it is {others}.",
                    )
                )


def _is_tie(seen: Counter[str], top_count: int) -> bool:
    return sum(1 for c in seen.values() if c == top_count) > 1


def _check_schema(objects: list[tuple[int, dict]], schema: dict, findings: list[dict]) -> None:
    required = schema.get("required", [])
    props = schema.get("properties", {})
    extra_ok = schema.get("additionalProperties", True)
    for n, obj in objects:
        missing = [k for k in required if k not in obj]
        if missing:
            findings.append(
                _finding(
                    "schema-missing-required",
                    n,
                    1,
                    "Missing required field"
                    + ("s " if len(missing) > 1 else " ")
                    + ", ".join(_short(k) for k in missing)
                    + ".",
                )
            )
        for k, spec in props.items():
            if k in obj and not _type_ok(obj[k], spec["type"]):
                declared = (
                    spec["type"] if isinstance(spec["type"], str) else " or ".join(spec["type"])
                )
                findings.append(
                    _finding(
                        "schema-type-mismatch",
                        n,
                        1,
                        f"Field {_short(k)} is {json_type(obj[k])}, but the schema declares "
                        f"{declared}.",
                    )
                )
        if not extra_ok:
            unknown = sorted(set(obj) - set(props))
            if unknown:
                findings.append(
                    _finding(
                        "schema-unknown-field",
                        n,
                        1,
                        "Field"
                        + ("s " if len(unknown) > 1 else " ")
                        + ", ".join(_short(k) for k in unknown)
                        + " not declared in the schema.",
                    )
                )


def validate_text(text: str, path: str = "<stdin>", options: Options | None = None) -> dict:
    """Validate JSON Lines text. A leading U+FEFF is treated as a byte order mark."""
    return validate_bytes(text.encode("utf-8"), path, options)
