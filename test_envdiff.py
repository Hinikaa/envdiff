"""Tests for envdiff. Run with: python3 -m unittest discover -v"""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import envdiff
from envdiff import diff, main, parse_env


def write_env(directory: str, name: str, content: str) -> str:
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


class ParseEnvTests(unittest.TestCase):
    def test_quotes_comments_and_blanks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_env(
                tmp,
                ".env",
                "\n# comment\nFOO=bar\nBAZ=\"quoted value\"\nQUX='single quoted'\n",
            )
            self.assertEqual(
                parse_env(path),
                {"FOO": "bar", "BAZ": "quoted value", "QUX": "single quoted"},
            )

    def test_export_prefix_handling(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_env(
                tmp,
                ".env",
                "export FOO=bar\n  export   BAR = baz\nexport_key=keep_prefix\n",
            )
            self.assertEqual(
                parse_env(path),
                {"FOO": "bar", "BAR": "baz", "export_key": "keep_prefix"},
            )

    def test_escaped_newlines_quotes_and_tabs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_env(
                tmp,
                ".env",
                (
                    'MULTI="line1\\nline2"\n'
                    'DQUOTED="say \\"hi\\"\\\\ok"\n'
                    "SQUOTED='it\\'s literal\\n'\n"
                    'TABBED="a\\tb"\n'
                ),
            )
            self.assertEqual(
                parse_env(path),
                {
                    "MULTI": "line1\nline2",
                    "DQUOTED": 'say "hi"\\ok',
                    "SQUOTED": "it's literal\\n",
                    "TABBED": "a\tb",
                },
            )

    def test_multiline_physical_quoted_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_env(
                tmp,
                ".env",
                'CERT="-----BEGIN-----\nABC123\n-----END-----"\nAFTER=ok\n',
            )
            self.assertEqual(
                parse_env(path),
                {"CERT": "-----BEGIN-----\nABC123\n-----END-----", "AFTER": "ok"},
            )

    def test_inline_comments_and_hashes_in_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_env(
                tmp,
                ".env",
                (
                    "PORT=8080 # server port\n"
                    'QUOTED="hello # not comment" # trailing comment\n'
                    "SINGLE='keep # hash' # comment\n"
                    "ACCENT=#f7768e\n"
                    "EMPTY_COMMENT= # only comment\n"
                    "URL_HASH=https://example.com/#top # link comment\n"
                ),
            )
            self.assertEqual(
                parse_env(path),
                {
                    "PORT": "8080",
                    "QUOTED": "hello # not comment",
                    "SINGLE": "keep # hash",
                    "ACCENT": "#f7768e",
                    "EMPTY_COMMENT": "",
                    "URL_HASH": "https://example.com/#top",
                },
            )

    def test_equals_in_value_and_malformed_line_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_env(
                tmp,
                ".env",
                "DSN=postgres://u:p@host/db?sslmode=require\nNO_EQUALS_HERE\n",
            )
            err = io.StringIO()
            with redirect_stderr(err):
                parsed = parse_env(path)
            self.assertEqual(parsed, {"DSN": "postgres://u:p@host/db?sslmode=require"})
            self.assertIn("skipping line with no '='", err.getvalue())


class DiffLogicTests(unittest.TestCase):
    def test_reports_missing_and_extra(self):
        base = {"A": "1", "B": "2", "C": "3"}
        other = {"A": "1", "C": "3", "D": "4"}
        missing, extra, changed = diff(base, other, check_values=False)
        self.assertEqual(missing, ["B"])
        self.assertEqual(extra, ["D"])
        self.assertEqual(changed, [])

    def test_reports_changed_values_only_when_requested(self):
        base = {"A": "1"}
        other = {"A": "2"}
        _, _, changed = diff(base, other, check_values=False)
        self.assertEqual(changed, [])
        _, _, changed = diff(base, other, check_values=True)
        self.assertEqual(changed, ["A"])

    def test_no_drift_when_identical(self):
        base = {"A": "1"}
        other = {"A": "1"}
        missing, extra, changed = diff(base, other, check_values=True)
        self.assertFalse(missing or extra or changed)


class CliAndFormattingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base_path = write_env(
            self.tmp.name,
            ".env.example",
            "APP_ENV=development\nDATABASE_URL=postgres://localhost/dev\nSTRIPE_WEBHOOK_SECRET=whsec_example\n",
        )
        self.other_path = write_env(
            self.tmp.name,
            ".env",
            "APP_ENV=development\nDATABASE_URL=postgres://prod-secret/app\nLEGACY_DEBUG=secret_extra_token\n",
        )
        self.same_path = write_env(
            self.tmp.name,
            ".env.same",
            "APP_ENV=development\nDATABASE_URL=postgres://localhost/dev\nSTRIPE_WEBHOOK_SECRET=whsec_example\n",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def _run_main(self, argv, env_overrides=None):
        out = io.StringIO()
        err = io.StringIO()
        env_patch = {"NO_COLOR": "", "FORCE_COLOR": ""}
        if env_overrides:
            env_patch.update(env_overrides)
        with mock.patch.dict(os.environ, env_patch, clear=False):
            with redirect_stdout(out), redirect_stderr(err):
                code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_check_gate_exit_codes(self):
        code, out, _ = self._run_main([self.base_path, self.other_path, "--check"])
        self.assertEqual(code, 1)
        self.assertIn("STRIPE_WEBHOOK_SECRET", out)
        self.assertIn("LEGACY_DEBUG", out)

        code_ok, out_ok, _ = self._run_main([self.base_path, self.same_path, "--check", "--values"])
        self.assertEqual(code_ok, 0)
        self.assertIn("no drift", out_ok)

    def test_mask_redacts_secrets_across_formats(self):
        for fmt in ("text", "json", "markdown"):
            code, out, _ = self._run_main(
                [self.base_path, self.other_path, "--values", "--mask", "--format", fmt]
            )
            self.assertEqual(code, 1)
            self.assertNotIn("prod-secret", out)
            self.assertNotIn("whsec_example", out)
            self.assertNotIn("secret_extra_token", out)
            self.assertIn("***", out)
            self.assertIn("DATABASE_URL", out)
            self.assertIn("STRIPE_WEBHOOK_SECRET", out)
            self.assertIn("LEGACY_DEBUG", out)

    def test_only_keys_omits_values_across_formats(self):
        code, text_out, _ = self._run_main(
            [self.base_path, self.other_path, "--values", "--only-keys", "--format", "text"]
        )
        self.assertEqual(code, 1)
        self.assertNotIn("prod-secret", text_out)
        self.assertNotIn("***", text_out)
        self.assertIn("DATABASE_URL", text_out)

        code, json_out, _ = self._run_main(
            [self.base_path, self.other_path, "--values", "--only-keys", "--format", "json"]
        )
        self.assertEqual(code, 1)
        payload = json.loads(json_out)
        self.assertEqual(payload["missing"], ["STRIPE_WEBHOOK_SECRET"])
        self.assertEqual(payload["extra"], ["LEGACY_DEBUG"])
        self.assertEqual(payload["changed"], ["DATABASE_URL"])

        code, md_out, _ = self._run_main(
            [self.base_path, self.other_path, "--values", "--only-keys", "--format", "markdown"]
        )
        self.assertEqual(code, 1)
        self.assertIn("| Status | Key |", md_out)
        self.assertNotIn("prod-secret", md_out)

    def test_json_format_structure(self):
        code, out, _ = self._run_main(
            [self.base_path, self.other_path, "--values", "--format", "json"]
        )
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertTrue(data["has_drift"])
        self.assertEqual(data["counts"], {"missing": 1, "extra": 1, "changed": 1})
        self.assertEqual(
            data["changed"],
            [
                {
                    "key": "DATABASE_URL",
                    "base": "postgres://localhost/dev",
                    "other": "postgres://prod-secret/app",
                }
            ],
        )

        code_ok, out_ok, _ = self._run_main(
            [self.base_path, self.same_path, "--values", "--format", "json"]
        )
        self.assertEqual(code_ok, 0)
        data_ok = json.loads(out_ok)
        self.assertFalse(data_ok["has_drift"])
        self.assertEqual(data_ok["counts"], {"missing": 0, "extra": 0, "changed": 0})

    def test_markdown_format_and_pipe_escaping(self):
        p1 = write_env(self.tmp.name, "a.env", 'PIPE_KEY="left|right"\n')
        p2 = write_env(self.tmp.name, "b.env", 'PIPE_KEY="a|b"\n')
        code, out, _ = self._run_main([p1, p2, "--values", "--format", "markdown"])
        self.assertEqual(code, 1)
        self.assertIn("| `changed` | `PIPE_KEY` | `left\\|right` | `a\\|b` |", out)

        code_ok, out_ok, _ = self._run_main([self.base_path, self.same_path, "--format", "markdown"])
        self.assertEqual(code_ok, 0)
        self.assertIn("No drift detected", out_ok)

    def test_no_color_flag_and_env_var(self):
        _, colored, _ = self._run_main(
            [self.base_path, self.other_path],
            env_overrides={"FORCE_COLOR": "1"},
        )
        self.assertIn("\x1b[", colored)

        _, flag_disabled, _ = self._run_main(
            [self.base_path, self.other_path, "--no-color"],
            env_overrides={"FORCE_COLOR": "1"},
        )
        self.assertNotIn("\x1b[", flag_disabled)

        _, env_disabled, _ = self._run_main(
            [self.base_path, self.other_path],
            env_overrides={"FORCE_COLOR": "1", "NO_COLOR": "1"},
        )
        self.assertNotIn("\x1b[", env_disabled)

    def test_missing_file_returns_exit_2(self):
        code, _, err = self._run_main([self.base_path, os.path.join(self.tmp.name, "missing.env")])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_help_and_version_subprocess(self):
        repo_dir = os.path.dirname(os.path.abspath(__file__))
        envdiff_py = os.path.join(repo_dir, "envdiff.py")

        ver = subprocess.run(
            [sys.executable, envdiff_py, "--version"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(ver.returncode, 0)
        self.assertIn(envdiff.__version__, ver.stdout)

        hlp = subprocess.run(
            [sys.executable, envdiff_py, "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(hlp.returncode, 0)
        self.assertIn("--mask", hlp.stdout)
        self.assertIn("--check", hlp.stdout)
        self.assertIn("--only-keys", hlp.stdout)
        self.assertIn("--format", hlp.stdout)
        self.assertIn("--no-color", hlp.stdout)


if __name__ == "__main__":
    unittest.main()
