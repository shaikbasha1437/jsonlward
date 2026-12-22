"""Command-line interface: inputs, formats, gates and exit codes."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from jsonlward.cli import main

SAMPLES = Path(__file__).resolve().parents[1] / "src" / "jsonlward" / "samples"


def run(args, capsys):
    code = main(args)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_demo_planted_exit_code(capsys):
    code, out, _ = run(["demo"], capsys)
    assert code == 1
    assert "samples/planted.jsonl" in out
    assert "Result: FAIL (fail-on error)" in out


def test_demo_clean(capsys):
    code, out, _ = run(["demo", "--clean"], capsys)
    assert code == 0
    assert "No issues found." in out


def test_demo_fail_on_none(capsys):
    assert run(["demo", "--fail-on", "none"], capsys)[0] == 0


def test_formats_are_valid(capsys, tmp_path):
    code, out, _ = run(["demo", "--json"], capsys)
    doc = json.loads(out)
    assert doc["tool"] == "jsonlward"
    assert doc["summary"]["error"] == 3
    assert len(doc["files"][0]["findings"]) == 13

    code, out, _ = run(["demo", "--sarif"], capsys)
    sarif = json.loads(out)
    assert sarif["version"] == "2.1.0"
    results = sarif["runs"][0]["results"]
    assert len(results) == 13
    assert results[0]["locations"][0]["physicalLocation"]["region"]["startLine"] == 1

    code, out, _ = run(["demo", "--markdown"], capsys)
    assert out.startswith("## jsonlward")
    assert "| Severity | Rule |" in out

    target = tmp_path / "report.txt"
    code, out, _ = run(["demo", "--clean", "-o", str(target)], capsys)
    assert code == 0 and out == ""
    assert "No issues found." in target.read_text()


def test_markdown_clean_and_suppressed(capsys):
    _, out, _ = run(["demo", "--clean", "--markdown"], capsys)
    assert "No unsuppressed issues found." in out
    _, out, _ = run(["demo", "--ignore", "blank-line", "--markdown"], capsys)
    assert "Suppressed: 1" in out
    _, out, _ = run(["demo", "--ignore", "blank-line"], capsys)
    assert "Suppressed:" in out and "(--ignore)" in out
    _, out, _ = run(
        ["demo", "--ignore", "utf8-bom,blank-line,mixed-line-endings,duplicate-id"], capsys
    )
    assert "invalid-utf8" in out


def test_rules(capsys):
    code, out, _ = run(["rules"], capsys)
    assert code == 0
    assert "16 rules: 5 error, 7 warning, 4 info." in out
    code, out, _ = run(["rules", "--json"], capsys)
    assert len(json.loads(out)) == 16


def test_no_command_prints_help(capsys):
    code, out, _ = run([], capsys)
    assert code == 2
    assert "validate" in out


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "jsonlward 0.1.0" in capsys.readouterr().out


def test_file_and_stdin(capsys, monkeypatch):
    path = SAMPLES / "clean.jsonl"
    assert run(["validate", str(path)], capsys)[0] == 0
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(path.read_bytes())))
    code, out, _ = run(["validate", "-"], capsys)
    assert code == 0 and "<stdin>" in out
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(b'{"a": }\n')))
    code, out, _ = run(["validate"], capsys)
    assert code == 1 and "malformed-json" in out


def test_directory(capsys, tmp_path):
    (tmp_path / "a.jsonl").write_text('{"id": 1}\n')
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.ndjson").write_text('{"id": 1}\n{"id": 1}\n')
    (sub / "notes.txt").write_text("ignored\n")
    git = tmp_path / ".git"
    git.mkdir()
    (git / "c.jsonl").write_text("not json\n")
    code, out, _ = run(["validate", str(tmp_path), "--json"], capsys)
    doc = json.loads(out)
    assert [f["path"] for f in doc["files"]] == [
        (tmp_path / "a.jsonl").as_posix(),
        (sub / "b.ndjson").as_posix(),
    ]
    assert code == 1


def test_fail_on_warning(tmp_path, capsys):
    p = tmp_path / "w.jsonl"
    p.write_bytes(b"\xef\xbb\xbf" + b'{"id": 1}\n')
    assert run(["validate", str(p)], capsys)[0] == 0
    assert run(["validate", str(p), "--fail-on", "warning"], capsys)[0] == 1


@pytest.mark.parametrize(
    "args, msg",
    [
        (["validate", "does-not-exist.jsonl"], "path not found"),
        (["validate", "x.jsonl", "--ignore", "nope"], "unknown rule id"),
        (["demo", "--ignore", ","], None),
    ],
)
def test_bad_input(args, msg, capsys):
    code, _, err = run(args, capsys)
    if msg is None:
        assert code in (0, 1)
    else:
        assert code == 2
        assert msg in err


def test_empty_directory(tmp_path, capsys):
    code, _, err = run(["validate", str(tmp_path)], capsys)
    assert code == 2 and "no JSON Lines files" in err


def test_unreadable_output(tmp_path, capsys):
    code, _, err = run(["demo", "-o", str(tmp_path / "missing" / "r.txt")], capsys)
    assert code == 2 and "cannot write" in err


def test_schema_option(tmp_path, capsys):
    schema = tmp_path / "schema.json"
    schema.write_text(
        json.dumps({"required": ["id", "name"], "properties": {"id": {"type": "integer"}}})
    )
    data = tmp_path / "d.jsonl"
    data.write_text('{"id": "1", "name": "a"}\n{"id": 2}\n')
    code, out, _ = run(["validate", str(data), "--schema", str(schema)], capsys)
    assert code == 1
    assert "schema-type-mismatch" in out and "schema-missing-required" in out

    bad = tmp_path / "bad.json"
    bad.write_text("{")
    code, _, err = run(["validate", str(data), "--schema", str(bad)], capsys)
    assert code == 2 and "not valid JSON" in err
    bad.write_text('{"pattern": 1}')
    code, _, err = run(["validate", str(data), "--schema", str(bad)], capsys)
    assert code == 2 and "unsupported keyword" in err
    code, _, err = run(["validate", str(data), "--schema", str(tmp_path / "none.json")], capsys)
    assert code == 2 and "cannot read schema" in err


def test_id_field_and_non_object_options(tmp_path, capsys):
    data = tmp_path / "d.jsonl"
    data.write_text('{"key": "a", "v": 1}\n{"key": "a", "v": 2}\n[1]\n')
    _, out, _ = run(["validate", str(data), "--id-field", "key"], capsys)
    assert "duplicate-id" in out
    _, out, _ = run(["validate", str(data), "--non-object", "never"], capsys)
    assert "non-object-record" not in out


def test_unreadable_file(tmp_path, capsys, monkeypatch):
    p = tmp_path / "d.jsonl"
    p.write_text("{}\n")

    def boom(self):
        raise OSError(13, "Permission denied")

    monkeypatch.setattr(Path, "read_bytes", boom)
    code, _, err = run(["validate", str(p)], capsys)
    assert code == 2 and "cannot read" in err


def test_dash_among_paths_reads_stdin(tmp_path, capsys, monkeypatch):
    p = tmp_path / "a.jsonl"
    p.write_text('{"id": 1}\n')
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(b'{"id": 2}\n')))
    code, out, _ = run(["validate", str(p), "-", "--json"], capsys)
    assert code == 0
    assert [f["path"] for f in json.loads(out)["files"]] == [p.as_posix(), "<stdin>"]
