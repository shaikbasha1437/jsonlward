"""Validation engine behaviour, rule by rule."""

from __future__ import annotations

import json

import pytest

from jsonlward import Options, load_schema, validate_bytes, validate_text
from jsonlward.rules import RULES
from jsonlward.validate import InputError, json_type


def rules_of(data, **kw):
    if isinstance(data, str):
        data = data.encode("utf-8")
    res = validate_bytes(data, "t.jsonl", Options(**kw))
    return [(f["line"], f["rule"]) for f in res["findings"]]


def findings_of(data, **kw):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return validate_bytes(data, "t.jsonl", Options(**kw))["findings"]


ROWS = [
    {"id": 1, "name": "a", "n": 1},
    {"id": 2, "name": "b", "n": 2},
    {"id": 3, "name": "c", "n": 3},
    {"id": 4, "name": "d", "n": 4},
]


def jl(rows, ending="\n"):
    return ending.join(json.dumps(r) for r in rows) + ending


def test_clean_consistent_file_has_no_findings():
    assert rules_of(jl(ROWS)) == []
    assert rules_of(jl(ROWS, "\r\n")) == []
    assert rules_of(jl(ROWS).rstrip("\n")) == []


def test_empty_file_and_single_record():
    assert rules_of(b"") == []
    assert rules_of('{"a": 1}') == []
    assert rules_of("[1, 2]\n[3]\n") == []


def test_malformed_json_reports_message_and_column():
    f = findings_of('{"a": 1}\n{"a": 2,}\n')
    assert [(x["line"], x["rule"]) for x in f] == [(2, "malformed-json")]
    # The column and wording of JSON syntax errors differ slightly between Python versions.
    assert f[0]["column"] in (8, 9)
    assert f[0]["message"].startswith("Invalid JSON: ")
    assert f"(column {f[0]['column']})" in f[0]["message"]


@pytest.mark.parametrize(
    "line",
    ["{'a': 1}", "{a: 1}", '{"a": 1} {"b": 2}', "", "// comment"],
)
def test_various_malformed_lines(line):
    data = '{"a": 1}\n' + line + '\n{"a": 2}\n'
    got = [r for _, r in rules_of(data)]
    if line == "":
        assert got == ["blank-line"]
    else:
        assert "malformed-json" in got


def test_extra_data_after_value():
    f = findings_of('{"a": 1} 2\n')
    assert f[0]["rule"] == "malformed-json"
    assert f[0]["column"] == 10
    assert "Extra data" in f[0]["message"]


def test_leading_whitespace_is_allowed():
    assert rules_of('   {"a": 1}\n\t{"a": 2}\n') == []


def test_unicode_line_separator_inside_string_is_not_a_line_break():
    assert rules_of('{"a": "x\u2028y"}\n{"a": "z"}\n') == []


def test_blank_lines():
    assert rules_of('{"a": 1}\n\n   \n{"a": 2}\n') == [(2, "blank-line"), (3, "blank-line")]


def test_non_standard_constants():
    f = findings_of('{"a": 1}\n{"a": NaN}\n{"a": Infinity}\n{"a": -Infinity}\n')
    consts = [x for x in f if x["rule"] == "non-standard-constant"]
    assert [x["line"] for x in consts] == [2, 3, 4]
    assert consts[0]["column"] == 7
    assert not [x for x in f if x["rule"] == "inconsistent-type"]


def test_duplicate_keys_nested():
    f = findings_of('{"a": 1, "a": 2, "b": {"c": 1, "c": 2}, "d": [{"e": 1, "e": 2}]}\n')
    msgs = [x["message"] for x in f if x["rule"] == "duplicate-key"]
    assert len(msgs) == 3
    assert 'Key "c" appears more than once in b.' in msgs
    assert 'Key "e" appears more than once in d[0].' in msgs


def test_non_object_auto_always_never():
    data = jl(ROWS) + "[1, 2]\n"
    assert rules_of(data) == [(5, "non-object-record")]
    assert rules_of("[1]\n[2]\n[3]\n") == []
    assert rules_of("[1]\n[2]\n[3]\n", non_object="always") == [
        (1, "non-object-record"),
        (2, "non-object-record"),
        (3, "non-object-record"),
    ]
    assert rules_of(data, non_object="never") == []
    half = '{"a": 1}\n[1]\n'
    assert rules_of(half) == []


def test_duplicate_ids_default_and_custom_field():
    data = (
        '{"id": 1, "k": "x"}\n{"id": 2, "k": "y"}\n{"id": 1.0, "k": "z"}\n{"id": "1", "k": "w"}\n'
    )
    f = findings_of(data)
    assert [(x["line"], x["rule"]) for x in f if x["rule"] == "duplicate-id"] == [
        (3, "duplicate-id")
    ]
    assert "already used on line 1" in [x for x in f if x["rule"] == "duplicate-id"][0]["message"]
    f = findings_of(data, id_field="k")
    assert [x for x in f if x["rule"] == "duplicate-id"] == []
    data2 = '{"k": "x", "id": 1}\n{"k": "x", "id": 2}\n'
    assert (2, "duplicate-id") in rules_of(data2, id_field="k")


def test_duplicate_id_skips_null_container_and_missing_ids():
    data = '{"id": null, "a": 1}\n{"id": null, "a": 2}\n{"a": 3}\n{"id": [1], "a": 4}\n{"id": [1], "a": 5}\n'
    assert [r for r in rules_of(data) if r[1] == "duplicate-id"] == []
    data = '{"id": NaN, "a": 1}\n{"id": NaN, "a": 2}\n'
    assert [r for r in rules_of(data) if r[1] == "duplicate-id"] == []
    data = '{"id": true, "a": 1}\n{"id": true, "a": 2}\n{"id": 1, "a": 3}\n'
    assert [r for r in rules_of(data) if r[1] == "duplicate-id"] == [(2, "duplicate-id")]


def test_missing_and_unexpected_fields():
    rows = [dict(r) for r in ROWS]
    del rows[1]["name"]
    rows[2]["extra"] = True
    got = rules_of(jl(rows))
    assert got == [(2, "missing-field"), (3, "unexpected-field")]


def test_field_in_exactly_half_is_neither_missing_nor_unexpected():
    data = '{"a": 1, "b": 2}\n{"a": 2}\n{"a": 3, "b": 1}\n{"a": 4}\n'
    assert rules_of(data) == []


def test_inconsistent_types():
    rows = [dict(r) for r in ROWS]
    rows[3]["n"] = "4"
    f = findings_of(jl(rows))
    assert [(x["line"], x["rule"]) for x in f] == [(4, "inconsistent-type")]
    assert 'Field "n" is string here' in f[0]["message"]


def test_integers_and_floats_are_one_type_and_bool_is_not_a_number():
    assert rules_of('{"n": 1}\n{"n": 2.5}\n{"n": 3}\n') == []
    got = rules_of('{"n": 1}\n{"n": 2}\n{"n": true}\n')
    assert got == [(3, "inconsistent-type")]


def test_type_tie_reports_every_record():
    got = rules_of('{"n": 1}\n{"n": "2"}\n')
    assert got == [(1, "inconsistent-type"), (2, "inconsistent-type")]


def test_arrays_and_objects_as_types():
    got = rules_of('{"n": [1]}\n{"n": [2]}\n{"n": {"a": 1}}\n')
    assert got == [(3, "inconsistent-type")]


def test_null_is_reported_separately():
    got = rules_of('{"n": 1}\n{"n": null}\n{"n": 3}\n')
    assert got == [(2, "null-value")]
    assert rules_of('{"n": null}\n{"n": null}\n') == []


def test_bom():
    assert rules_of(b"\xef\xbb\xbf" + jl(ROWS).encode()) == [(1, "utf8-bom")]
    assert validate_text("\ufeff" + jl(ROWS))["findings"][0]["rule"] == "utf8-bom"


def test_invalid_utf8_lines_are_not_parsed():
    data = b'{"a": "ok"}\n{"a": "\xff\xfe"}\n{"a": "x"}\n\xe2\x82'
    f = findings_of(data)
    assert [(x["line"], x["column"], x["rule"]) for x in f] == [
        (2, 8, "invalid-utf8"),
        (4, 1, "invalid-utf8"),
    ]
    assert "FF FE" in f[0]["message"]
    assert "unexpected end of data" in f[1]["message"]


def test_invalid_utf8_after_newline_counts_lines():
    f = findings_of(b'{"a": 1}\n\xff\n{"a": 2}\n')
    assert (2, "invalid-utf8") in [(x["line"], x["rule"]) for x in f]


def test_mixed_line_endings():
    f = findings_of('{"a": 1}\r\n{"a": 2}\n{"a": 3}\r\n')
    assert [(x["line"], x["rule"]) for x in f] == [(2, "mixed-line-endings")]
    assert "LF 1, CRLF 2" in f[0]["message"]
    f = findings_of('{"a": 1}\r{"a": 2}\r')
    assert f == []


def test_ignore_moves_findings_to_suppressed():
    res = validate_bytes(b'{"a": 1}\n\n', "t", Options(ignore={"blank-line"}))
    assert res["findings"] == []
    assert res["suppressed"][0]["suppressed_by"] == "--ignore"


SCHEMA = {
    "type": "object",
    "required": ["id", "email"],
    "properties": {
        "id": {"type": "integer"},
        "email": {"type": "string"},
        "note": {"type": ["string", "null"]},
        "tags": {"type": "array"},
        "ok": {"type": "boolean"},
        "meta": {"type": "object"},
        "score": {"type": "number"},
    },
    "additionalProperties": False,
}


def test_schema_checks():
    data = (
        '{"id": 1, "email": "a@example.com", "score": 2}\n'
        '{"id": "2", "note": null}\n'
        '{"id": 3, "email": "c@example.com", "zzz": 1, "ok": true, "tags": [], "meta": {}}\n'
        "[1]\n"
    )
    got = rules_of(data, schema=load_schema(SCHEMA))
    assert (2, "schema-type-mismatch") in got
    assert (2, "schema-missing-required") in got
    assert (3, "schema-unknown-field") in got
    assert not [g for g in got if g[0] in (1, 4) and g[1].startswith("schema")]


@pytest.mark.parametrize(
    "schema, msg",
    [
        ([], "must be a JSON object"),
        ({"$schema": "x"}, "unsupported keyword"),
        ({"type": "array"}, 'must be "object"'),
        ({"required": "id"}, "list of field names"),
        ({"properties": []}, "must be an object"),
        ({"properties": {"a": "string"}}, 'only "type"'),
        ({"properties": {"a": {"type": "str"}}}, 'needs a "type"'),
        ({"properties": {"a": {"type": []}}}, 'needs a "type"'),
        ({"additionalProperties": 1}, "true or false"),
    ],
)
def test_bad_schemas_are_rejected(schema, msg):
    with pytest.raises(InputError, match=msg.replace('"', ".").replace("[", ".").replace("$", ".")):
        load_schema(schema)


def test_valid_schema_is_returned():
    assert load_schema({"required": ["a"]}) == {"required": ["a"]}


def test_json_type_names():
    assert [json_type(v) for v in (None, True, 1, 1.5, float("nan"), "s", [], {})] == [
        "null",
        "boolean",
        "integer",
        "number",
        "non-standard number",
        "string",
        "array",
        "object",
    ]


def test_long_values_are_shortened():
    key = "k" * 60
    f = findings_of('{"' + key + '": 1, "' + key + '": 2}\n')
    assert any("..." in x["message"] for x in f if x["rule"] == "duplicate-key")


def test_every_rule_id_is_documented():
    assert len(RULES) == 16


def test_truncated_utf8_sequence_after_valid_text_on_later_line():
    f = findings_of(b'{"a": 1}\n{"a": 2}\n\xc3')
    assert [(x["line"], x["rule"]) for x in f] == [(3, "invalid-utf8")]
    assert "unexpected end of data" in f[0]["message"]


def test_invalid_run_followed_by_valid_multibyte_text():
    f = findings_of('{"a": "'.encode() + b"\xff" + '\u00e9"}\n'.encode("latin-1"))
    assert [x["rule"] for x in f] == ["invalid-utf8"]


def test_deep_nesting_is_reported_not_crashed():
    depth = 200000
    f = findings_of("[" * depth + "]" * depth + "\n")
    assert [x["rule"] for x in f] == ["malformed-json"]
    assert "nesting too deep" in f[0]["message"]


def test_separate_invalid_runs_on_one_line_are_separate_findings():
    f = findings_of(b'{"a": "\xff ok \xfe"}\n')
    assert [(x["line"], x["column"], x["rule"]) for x in f] == [
        (1, 8, "invalid-utf8"),
        (1, 13, "invalid-utf8"),
    ]


def test_invalid_byte_column_counts_from_line_start_after_replacement():
    f = findings_of(b'{"a": 1}\n{"b": "\xff\xfe"}\n')
    assert [(x["line"], x["column"]) for x in f if x["rule"] == "invalid-utf8"] == [(2, 8)]
