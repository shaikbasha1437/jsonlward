"""The README stays in step with the package."""

from __future__ import annotations

import io
from contextlib import redirect_stdout
from pathlib import Path

from jsonlward.cli import main
from jsonlward.rules import RULES, rule_list

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_readme_basics():
    assert README.startswith("# jsonlward")
    assert "not on PyPI yet" in README
    assert 'pip install "jsonlward @ git+https://github.com/shaikbasha1437/jsonlward.git"' in README
    assert "github.io" not in README
    assert "Live demo" not in README
    for word in (
        "--json",
        "--markdown",
        "--sarif",
        "--fail-on",
        "--ignore",
        "--id-field",
        "--schema",
        "--non-object",
        "jsonlward rules",
        "jsonlward demo --clean",
        "stdin",
    ):
        assert word in README, word
    assert "## Limits" in README


def test_readme_rule_table_lists_every_rule():
    for rule in rule_list():
        row = f"| {rule['id']} | {rule['severity']} | {rule['category']} | {rule['description']} |"
        assert row in README, rule["id"]
    assert len(RULES) == 16


def test_readme_sample_output_is_real():
    out = io.StringIO()
    with redirect_stdout(out):
        assert main(["demo"]) == 1
    block = out.getvalue().rstrip("\n")
    assert block in README


def test_readme_cli_examples_run():
    for args in (["rules"], ["demo", "--fail-on", "none"], ["demo", "--clean"]):
        out = io.StringIO()
        with redirect_stdout(out):
            assert main(args) == 0
        assert out.getvalue().strip()


def test_examples_exist():
    workflow = (ROOT / "examples" / "github-actions.yml").read_text(encoding="utf-8")
    assert "git+https://github.com/shaikbasha1437/jsonlward.git" in workflow
    assert (ROOT / "LICENSE").read_text().startswith("MIT License")
    assert "0.1.0" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_no_browser_demo_files():
    names = {p.name for p in ROOT.rglob("*") if ".git" not in p.parts and "dev-venv" not in p.parts}
    assert "docs" not in {p.name for p in ROOT.iterdir()}
    assert not [n for n in names if n.endswith((".js", ".html", ".css"))]
    assert not (ROOT / ".github" / "workflows" / "pages.yml").exists()
