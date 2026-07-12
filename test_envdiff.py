"""Run with: python3 test_envdiff.py -- writes real temp files."""

import os
import tempfile

from envdiff import diff, parse_env


def write(tmp, name, content):
    path = os.path.join(tmp, name)
    with open(path, "w") as f:
        f.write(content)
    return path


def test_parse_env_handles_quotes_comments_and_blanks():
    with tempfile.TemporaryDirectory() as tmp:
        path = write(tmp, ".env", "\n# comment\nFOO=bar\nBAZ=\"quoted value\"\nQUX='single quoted'\n")
        values = parse_env(path)
        assert values == {"FOO": "bar", "BAZ": "quoted value", "QUX": "single quoted"}


def test_diff_reports_missing_and_extra():
    base = {"A": "1", "B": "2", "C": "3"}
    other = {"A": "1", "C": "3", "D": "4"}
    missing, extra, changed = diff(base, other, check_values=False)
    assert missing == ["B"]
    assert extra == ["D"]
    assert changed == []


def test_diff_reports_changed_values_only_when_requested():
    base = {"A": "1"}
    other = {"A": "2"}
    missing, extra, changed = diff(base, other, check_values=False)
    assert changed == []
    missing, extra, changed = diff(base, other, check_values=True)
    assert changed == ["A"]


def test_no_drift_when_identical():
    base = {"A": "1"}
    other = {"A": "1"}
    missing, extra, changed = diff(base, other, check_values=True)
    assert not missing and not extra and not changed


if __name__ == "__main__":
    test_parse_env_handles_quotes_comments_and_blanks()
    test_diff_reports_missing_and_extra()
    test_diff_reports_changed_values_only_when_requested()
    test_no_drift_when_identical()
    print("ok")
