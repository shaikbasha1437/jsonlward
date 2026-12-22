"""Command-line interface for jsonlward."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .report import FAIL_ON, build_result, render
from .rules import RULES, rule_list
from .samples import sample_bytes
from .validate import NON_OBJECT, InputError, Options, load_schema, validate_bytes

EXIT_OK = 0
EXIT_GATE = 1
EXIT_BAD_INPUT = 2

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".tox", ".mypy_cache"}
SUFFIXES = (".jsonl", ".ndjson", ".jsonlines", ".ldjson")


class CliError(Exception):
    """Bad command-line input."""


def _add_output_flags(p: argparse.ArgumentParser) -> None:
    g = p.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_const", const="json", dest="format", help="JSON output")
    g.add_argument(
        "--markdown", action="store_const", const="markdown", dest="format", help="Markdown output"
    )
    g.add_argument(
        "--sarif", action="store_const", const="sarif", dest="format", help="SARIF 2.1.0 output"
    )
    p.set_defaults(format="text")
    p.add_argument(
        "--fail-on",
        choices=FAIL_ON,
        default="error",
        help="exit 1 when a finding of this severity or worse exists (default: error)",
    )
    p.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="RULE_ID",
        help="suppress a rule everywhere (repeatable, or comma-separated)",
    )
    p.add_argument("-o", "--output", metavar="FILE", help="write the report to FILE")


def _add_check_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--id-field",
        default="id",
        metavar="FIELD",
        help="field used to detect duplicate records (default: id, checked only when present)",
    )
    p.add_argument(
        "--schema",
        metavar="FILE",
        help="JSON schema file: a subset with type, required, properties and additionalProperties",
    )
    p.add_argument(
        "--non-object",
        choices=NON_OBJECT,
        default="auto",
        help="report records that are not objects: auto (only when most records are objects, "
        "the default), always, or never",
    )
    _add_output_flags(p)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jsonlward",
        description="Validate JSON Lines (.jsonl, .ndjson) files.",
    )
    parser.add_argument("--version", action="version", version=f"jsonlward {__version__}")
    sub = parser.add_subparsers(dest="command")

    val = sub.add_parser("validate", help="validate a file, a directory, or stdin (-)")
    val.add_argument(
        "paths",
        nargs="*",
        help="JSON Lines files or directories (a directory is searched recursively for .jsonl, "
        ".ndjson, .jsonlines and .ldjson files); use - or no path to read stdin",
    )
    _add_check_flags(val)

    rules = sub.add_parser("rules", help="list the rule catalog")
    rules.add_argument("--json", action="store_true", help="JSON output")

    demo = sub.add_parser("demo", help="validate the bundled sample with planted issues")
    demo.add_argument("--clean", action="store_true", help="use the clean sample instead")
    _add_check_flags(demo)
    return parser


def _disabled(ids: list[str]) -> set[str]:
    out: set[str] = set()
    for item in ids:
        for part in item.split(","):
            part = part.strip()
            if not part:
                continue
            if part not in RULES:
                raise CliError(f"unknown rule id {part!r} in --ignore")
            out.add(part)
    return out


def _schema(path: str | None) -> dict | None:
    if path is None:
        return None
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise CliError(f"cannot read schema {path}: {exc.strerror or exc}") from exc
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CliError(f"schema {path} is not valid JSON: {exc}") from exc
    try:
        return load_schema(data)
    except InputError as exc:
        raise CliError(f"schema {path}: {exc}") from exc


def _jsonl_files(directory: Path) -> list[Path]:
    found: list[Path] = []
    for p in directory.rglob("*"):
        rel = p.relative_to(directory)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]):
            continue
        if p.is_file() and p.name.lower().endswith(SUFFIXES):
            found.append(p)
    return sorted(found, key=lambda p: p.as_posix())


def _read(p: Path) -> bytes:
    try:
        return p.read_bytes()
    except OSError as exc:
        raise CliError(f"cannot read {p.as_posix()}: {exc.strerror or exc}") from exc


def collect_sources(paths: list[str]) -> list[tuple[str, bytes]]:
    """Return (label, bytes) pairs for the given paths, reading stdin for - or no path."""
    if not paths or paths == ["-"]:
        return [("<stdin>", sys.stdin.buffer.read())]
    sources: list[tuple[str, bytes]] = []
    for raw in paths:
        if raw == "-":
            sources.append(("<stdin>", sys.stdin.buffer.read()))
            continue
        p = Path(raw)
        if p.is_dir():
            files = _jsonl_files(p)
            if not files:
                raise CliError(f"no JSON Lines files (.jsonl, .ndjson) found in {raw}")
            sources += [(f.as_posix(), _read(f)) for f in files]
        elif p.is_file():
            sources.append((p.as_posix(), _read(p)))
        else:
            raise CliError(f"path not found: {raw}")
    return sources


def _emit(text: str, output: str | None) -> None:
    if output:
        try:
            Path(output).write_text(text, encoding="utf-8")
        except OSError as exc:
            raise CliError(f"cannot write {output}: {exc.strerror or exc}") from exc
    else:
        sys.stdout.write(text)


def _rules(as_json: bool) -> int:
    rules = rule_list()
    if as_json:
        sys.stdout.write(json.dumps(rules, indent=2) + "\n")
        return EXIT_OK
    wid = max(len(r["id"]) for r in rules)
    wsev = max(len(r["severity"]) for r in rules)
    wcat = max(len(r["category"]) for r in rules)
    sys.stdout.write(f"{'RULE':<{wid}}  {'SEVERITY':<{wsev}}  {'CATEGORY':<{wcat}}  DESCRIPTION\n")
    for r in rules:
        sys.stdout.write(
            f"{r['id']:<{wid}}  {r['severity']:<{wsev}}  {r['category']:<{wcat}}  {r['description']}\n"
        )
    counts = {s: sum(1 for r in rules if r["severity"] == s) for s in ("error", "warning", "info")}
    sys.stdout.write(
        f"\n{len(rules)} rules: {counts['error']} error, {counts['warning']} warning,"
        f" {counts['info']} info.\n"
    )
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return EXIT_BAD_INPUT
    try:
        if args.command == "rules":
            return _rules(args.json)
        options = Options(
            id_field=args.id_field,
            ignore=_disabled(args.ignore),
            non_object=args.non_object,
            schema=_schema(args.schema),
        )
        if args.command == "validate":
            sources = collect_sources(args.paths)
        else:
            which = "clean" if args.clean else "planted"
            sources = [(f"samples/{which}.jsonl", sample_bytes(which))]
        files = [validate_bytes(data, label, options) for label, data in sources]
        result = build_result(files, args.fail_on)
        _emit(render(result, args.format), args.output)
        return EXIT_GATE if result["failed"] else EXIT_OK
    except (CliError, InputError) as exc:
        sys.stderr.write(f"jsonlward: error: {exc}\n")
        return EXIT_BAD_INPUT
    except BrokenPipeError:  # pragma: no cover
        return EXIT_OK
