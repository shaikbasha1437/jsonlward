"""Bundled samples: every planted issue is found, with no extras, and the clean sample is clean."""

from __future__ import annotations

from jsonlward.rules import RULES
from jsonlward.samples import SAMPLES, sample_bytes
from jsonlward.validate import validate_bytes

PLANTED = [
    (1, "utf8-bom"),
    (3, "blank-line"),
    (5, "inconsistent-type"),
    (5, "mixed-line-endings"),
    (6, "duplicate-id"),
    (7, "missing-field"),
    (8, "unexpected-field"),
    (9, "duplicate-key"),
    (10, "non-standard-constant"),
    (11, "non-object-record"),
    (12, "malformed-json"),
    (14, "null-value"),
    (15, "invalid-utf8"),
]


def test_planted_sample_finds_every_issue_and_no_extras():
    res = validate_bytes(sample_bytes("planted"), "samples/planted.jsonl")
    got = [(f["line"], f["rule"]) for f in res["findings"]]
    assert got == PLANTED
    assert len(got) == 13
    assert res["records"] == 12


def test_clean_sample_has_no_findings():
    res = validate_bytes(sample_bytes("clean"), "samples/clean.jsonl")
    assert res["findings"] == []
    assert res["records"] == 6


def test_samples_use_example_domains_only():
    for which in SAMPLES:
        text = sample_bytes(which).decode("utf-8", errors="replace")
        for piece in text.split('"'):
            if "@" in piece:
                assert piece.endswith("@example.com"), piece


def test_planted_rules_are_known():
    assert {r for _, r in PLANTED} <= set(RULES)


def test_unknown_sample():
    import pytest

    with pytest.raises(ValueError):
        sample_bytes("missing")
