<div align="center">
  <img src="logo.png" alt="envdiff logo" width="110" />
  <h1>envdiff</h1>
  <p>A zero-dependency CLI to catch missing, extra, and drifted <code>.env</code> keys before they break production.</p>

  <p>
    <a href="https://github.com/Hinikaa/envdiff/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Hinikaa/envdiff/ci.yml?branch=main&label=CI&style=flat-square" alt="CI" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-f7768e?style=flat-square" alt="License: MIT" /></a>
    <img src="https://img.shields.io/badge/python-3.10%2B-7aa2f7?style=flat-square" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-9ece6a?style=flat-square" alt="Linux | macOS" />
  </p>

  <img src="demo.gif" alt="envdiff demo" />
</div>

---

## What is envdiff?

**envdiff** compares two `.env` files — typically `.env.example` and `.env` — and reports keys that are missing, extra, or have changed values. It runs on the Python standard library alone, masks secrets on demand for safe CI logs and PR comments, and exits non-zero whenever drift is detected.

## Install

Run directly from source with zero dependencies:

```bash
git clone https://github.com/Hinikaa/envdiff.git
cd envdiff
python3 envdiff.py .env.example .env
```

Or install as a CLI command via `pip`:

```bash
pip install .
envdiff --version
```

## Quick tour

Compare keys and changed values with colored text output:

```bash
$ envdiff .env.example .env --values
missing from .env (present in .env.example):
  - STRIPE_WEBHOOK_SECRET = whsec_example_key
extra in .env (not in .env.example):
  + DEBUG_TOKEN = tok_live_987654321
different values (present in both):
  ~ DATABASE_URL: postgres://localhost:5432/app_dev -> postgres://prod-db.internal/app
1 missing, 1 extra, 1 changed
```

Redact secret values in CI logs or PR comments with `--mask --format markdown`:

```bash
$ envdiff .env.example .env --values --mask --format markdown
### envdiff: `.env.example` -> `.env`

| Status | Key | Base | Other |
| --- | --- | --- | --- |
| `missing` | `STRIPE_WEBHOOK_SECRET` | `***` | — |
| `extra` | `DEBUG_TOKEN` | — | `***` |
| `changed` | `DATABASE_URL` | `***` | `***` |

Summary: 1 missing, 1 extra, 1 changed
```

Emit machine-readable output with `--format json`:

```bash
$ envdiff .env.example .env --values --mask --format json
{
  "base": ".env.example",
  "other": ".env",
  "has_drift": true,
  "counts": {
    "missing": 1,
    "extra": 1,
    "changed": 1
  },
  "missing": [
    {
      "key": "STRIPE_WEBHOOK_SECRET",
      "base": "***"
    }
  ],
  "extra": [
    {
      "key": "DEBUG_TOKEN",
      "other": "***"
    }
  ],
  "changed": [
    {
      "key": "DATABASE_URL",
      "base": "***",
      "other": "***"
    }
  ]
}
```

Use `--check` in CI pipelines (drift exits `1`, clean files exit `0`, unreadable files exit `2`):

```bash
envdiff .env.example .env --check --only-keys
```

## Options & reference

```text
usage: envdiff [-h] [--values] [--mask] [--only-keys] [--check]
               [--format {text,json,markdown}] [--no-color] [-V]
               base other
```

| Flag | Description |
| --- | --- |
| `base` | Reference file (for example, `.env.example`) |
| `other` | Target file to check against `base` (for example, `.env`) |
| `--values` | Also report keys present in both files whose values differ |
| `--mask` | Redact values as `***` while preserving `missing` / `extra` / `changed` status |
| `--only-keys` | Omit all values from output and print key names only |
| `--check` | Exit with code `1` on any drift for CI gates (also the default exit behavior) |
| `--format {text,json,markdown}` | Output format (default: `text`) |
| `--no-color` | Disable ANSI colors (also honors `NO_COLOR`) |
| `-h`, `--help` | Show help message and exit |
| `-V`, `--version` | Show version (`0.2.0`) and exit |

Supported `.env` syntax:
- `KEY=value` and `export KEY=value` declarations
- Single-quoted (`'...'`) and double-quoted (`"..."`) values
- Escaped sequences in double quotes (`\n`, `\r`, `\t`, `\"`, `\\`), escaped quotes in single quotes (`\'`), and physical multiline quoted blocks
- Full-line `#` comments and inline `#` comments preceded by whitespace (`PORT=8080 # server port`), while keeping unquoted `#` inside tokens such as `ACCENT=#f7768e`

## What envdiff doesn't do

- **Does not evaluate shell expansions** (`$(cmd)` or `${VAR}` interpolation) — values are compared safely without executing anything.
- **Does not mutate or auto-sync files** — `envdiff` is strictly read-only.
- **Does not validate schemas or types** — it diffs structure and values, leaving runtime validation to your app.

## How it compares

| Tool | Zero dependencies | Secret masking (`--mask`) | JSON & Markdown output | CI exit codes |
| --- | --- | --- | --- | --- |
| **envdiff** | Yes (stdlib only) | Yes | Yes | Yes (`0` / `1` / `2`) |
| `diff -u` | Yes | No (leaks secrets) | No | Yes |
| `dotenv-linter` | Compiled binary | No | Partial | Yes |
| Custom `grep`/`comm` | Yes | No | No | Fragile on quotes/exports |

## Under the hood

- Single-file Python module (`envdiff.py`) using only `argparse`, `json`, `os`, and `sys`.
- Stateful character scanner for quoted values handles multiline blocks, escaped quotes, and inline comments without regex backtracking.
- Tested with Python's built-in `unittest` suite (`python3 -m unittest discover -v`).

## License

MIT — see [LICENSE](LICENSE).
