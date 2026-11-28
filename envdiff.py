#!/usr/bin/env python3
"""Diff two .env files: missing keys, extra keys, and changed values.

Exits non-zero on any drift, so it works as a CI or pre-deploy gate:
    python3 envdiff.py .env.example .env --check
"""

import argparse
import json
import os
import sys

__version__ = "0.2.0"

_ANSI = {
    "reset": "\x1b[0m",
    "bold": "\x1b[1m",
    "dim": "\x1b[2m",
    "red": "\x1b[31m",
    "green": "\x1b[32m",
    "yellow": "\x1b[33m",
    "blue": "\x1b[34m",
    "cyan": "\x1b[36m",
    "gray": "\x1b[90m",
}

_MASK = "***"


def _strip_export_prefix(key: str) -> str:
    """Strip a leading 'export ' keyword from a variable name if present."""
    if key.startswith("export") and len(key) > 6 and key[6].isspace():
        return key[6:].lstrip()
    return key


def _find_unquoted_comment(text: str) -> int:
    """Return index of inline '#' preceded by whitespace, or -1 if none."""
    for i, ch in enumerate(text):
        if ch == "#" and i > 0 and text[i - 1].isspace():
            return i
    return -1


def _parse_quoted_value(lines: list[str], idx: int, initial: str, quote: str) -> tuple[str, int]:
    """Parse a single- or double-quoted .env value, supporting escapes and multiline strings."""
    buf: list[str] = []
    pos = 1
    current = initial

    while True:
        length = len(current)
        while pos < length:
            ch = current[pos]
            if ch == "\\":
                if pos + 1 < length:
                    nxt = current[pos + 1]
                    if quote == '"':
                        escapes = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
                        if nxt in escapes:
                            buf.append(escapes[nxt])
                            pos += 2
                            continue
                    else:
                        if nxt in ("'", "\\"):
                            buf.append(nxt)
                            pos += 2
                            continue
                    buf.append("\\" + nxt)
                    pos += 2
                    continue
                # Trailing backslash at end of line inside multiline quote: join next line
                pos += 1
                continue
            if ch == quote:
                return "".join(buf), idx
            buf.append(ch)
            pos += 1

        # Reached end of current line without closing quote; continue onto next line if available
        if idx + 1 >= len(lines):
            return "".join(buf), idx
        buf.append("\n")
        idx += 1
        current = lines[idx].rstrip("\r\n")
        pos = 0


def parse_env(path: str) -> dict[str, str]:
    """Parse a .env file into an ordered dict of KEY -> value."""
    values: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()

    idx = 0
    while idx < len(lines):
        raw_line = lines[idx]
        lineno = idx + 1
        line = raw_line.strip()
        if not line or line.startswith("#"):
            idx += 1
            continue
        if "=" not in line:
            print(
                f"warning: {path}:{lineno}: skipping line with no '=': {raw_line!r}",
                file=sys.stderr,
            )
            idx += 1
            continue

        raw_key, _, raw_val = raw_line.rstrip("\r\n").partition("=")
        key = _strip_export_prefix(raw_key.strip())
        if not key:
            print(
                f"warning: {path}:{lineno}: skipping line with empty key: {raw_line!r}",
                file=sys.stderr,
            )
            idx += 1
            continue

        val_part = raw_val.lstrip()
        if val_part.startswith(('"', "'")):
            quote = val_part[0]
            value, idx = _parse_quoted_value(lines, idx, val_part, quote)
        else:
            comment_idx = _find_unquoted_comment(raw_val)
            unquoted = raw_val[:comment_idx] if comment_idx != -1 else raw_val
            value = unquoted.strip()

        values[key] = value
        idx += 1

    return values


def diff(
    base: dict[str, str],
    other: dict[str, str],
    check_values: bool = False,
) -> tuple[list[str], list[str], list[str]]:
    """Compare two env dicts and return sorted (missing, extra, changed) key lists."""
    base_keys = set(base)
    other_keys = set(other)

    missing = sorted(base_keys - other_keys)
    extra = sorted(other_keys - base_keys)
    changed: list[str] = []
    if check_values:
        for key in sorted(base_keys & other_keys):
            if base[key] != other[key]:
                changed.append(key)

    return missing, extra, changed


def _should_use_color(no_color_flag: bool) -> bool:
    if no_color_flag:
        return False
    if os.environ.get("NO_COLOR", "") != "":
        return False
    if os.environ.get("FORCE_COLOR", "") not in ("", "0"):
        return True
    return sys.stdout.isatty()


def _paint(text: str, *styles: str, color: bool) -> str:
    if not color or not styles:
        return text
    prefix = "".join(_ANSI[s] for s in styles)
    return f"{prefix}{text}{_ANSI['reset']}"


def _display_val(value: str, mask: bool) -> str:
    if mask:
        return _MASK
    return value.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def _format_text(
    base_name: str,
    other_name: str,
    base: dict[str, str],
    other: dict[str, str],
    missing: list[str],
    extra: list[str],
    changed: list[str],
    *,
    mask: bool,
    only_keys: bool,
    color: bool,
) -> str:
    if not missing and not extra and not changed:
        return _paint("no drift", "green", "bold", color=color)

    out: list[str] = []
    if missing:
        out.append(
            _paint(f"missing from {other_name} (present in {base_name}):", "red", "bold", color=color)
        )
        for key in missing:
            if only_keys:
                out.append(f"  {_paint('-', 'red', color=color)} {key}")
            else:
                val = _display_val(base[key], mask)
                out.append(
                    f"  {_paint('-', 'red', color=color)} {key} {_paint('=', 'gray', color=color)} {_paint(val, 'dim', color=color)}"
                )

    if extra:
        out.append(
            _paint(f"extra in {other_name} (not in {base_name}):", "green", "bold", color=color)
        )
        for key in extra:
            if only_keys:
                out.append(f"  {_paint('+', 'green', color=color)} {key}")
            else:
                val = _display_val(other[key], mask)
                out.append(
                    f"  {_paint('+', 'green', color=color)} {key} {_paint('=', 'gray', color=color)} {_paint(val, 'dim', color=color)}"
                )

    if changed:
        out.append(_paint("different values (present in both):", "yellow", "bold", color=color))
        for key in changed:
            if only_keys:
                out.append(f"  {_paint('~', 'yellow', color=color)} {key}")
            else:
                bval = _display_val(base[key], mask)
                oval = _display_val(other[key], mask)
                out.append(
                    f"  {_paint('~', 'yellow', color=color)} {key}: {_paint(bval, 'red', color=color)} {_paint('->', 'gray', color=color)} {_paint(oval, 'green', color=color)}"
                )

    summary = f"{len(missing)} missing, {len(extra)} extra, {len(changed)} changed"
    out.append(_paint(summary, "gray", color=color))
    return "\n".join(out)


def _format_json(
    base_name: str,
    other_name: str,
    base: dict[str, str],
    other: dict[str, str],
    missing: list[str],
    extra: list[str],
    changed: list[str],
    *,
    mask: bool,
    only_keys: bool,
) -> str:
    has_drift = bool(missing or extra or changed)
    if only_keys:
        missing_data = missing
        extra_data = extra
        changed_data = changed
    else:
        missing_data = [{"key": k, "base": _MASK if mask else base[k]} for k in missing]
        extra_data = [{"key": k, "other": _MASK if mask else other[k]} for k in extra]
        changed_data = [
            {
                "key": k,
                "base": _MASK if mask else base[k],
                "other": _MASK if mask else other[k],
            }
            for k in changed
        ]

    payload = {
        "base": base_name,
        "other": other_name,
        "has_drift": has_drift,
        "counts": {
            "missing": len(missing),
            "extra": len(extra),
            "changed": len(changed),
        },
        "missing": missing_data,
        "extra": extra_data,
        "changed": changed_data,
    }
    return json.dumps(payload, indent=2)


def _md_cell(text: str) -> str:
    escaped = text.replace("|", "\\|")
    return f"`{escaped}`"


def _format_markdown(
    base_name: str,
    other_name: str,
    base: dict[str, str],
    other: dict[str, str],
    missing: list[str],
    extra: list[str],
    changed: list[str],
    *,
    mask: bool,
    only_keys: bool,
) -> str:
    if not missing and not extra and not changed:
        return f"No drift detected between `{base_name}` and `{other_name}`."

    lines = [f"### envdiff: `{base_name}` -> `{other_name}`", ""]
    if only_keys:
        lines.extend(["| Status | Key |", "| --- | --- |"])
        for k in missing:
            lines.append(f"| `missing` | `{k}` |")
        for k in extra:
            lines.append(f"| `extra` | `{k}` |")
        for k in changed:
            lines.append(f"| `changed` | `{k}` |")
    else:
        lines.extend(["| Status | Key | Base | Other |", "| --- | --- | --- | --- |"])
        for k in missing:
            lines.append(f"| `missing` | `{k}` | {_md_cell(_display_val(base[k], mask))} | — |")
        for k in extra:
            lines.append(f"| `extra` | `{k}` | — | {_md_cell(_display_val(other[k], mask))} |")
        for k in changed:
            bcell = _md_cell(_display_val(base[k], mask))
            ocell = _md_cell(_display_val(other[k], mask))
            lines.append(f"| `changed` | `{k}` | {bcell} | {ocell} |")

    lines.extend(["", f"Summary: {len(missing)} missing, {len(extra)} extra, {len(changed)} changed"])
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="envdiff",
        description="Diff two .env files: missing keys, extra keys, and changed values.",
    )
    parser.add_argument("base", help="reference file, e.g. .env.example")
    parser.add_argument("other", help="target file to check against base, e.g. .env")
    parser.add_argument(
        "--values",
        action="store_true",
        help="also report keys present in both files with different values",
    )
    parser.add_argument(
        "--mask",
        action="store_true",
        help="redact values while still showing changed/missing/extra status",
    )
    parser.add_argument(
        "--only-keys",
        action="store_true",
        help="display only key names without values",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit non-zero (1) on any drift for CI gates (default behavior)",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json", "markdown"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors (also honors NO_COLOR)",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        base = parse_env(args.base)
        other = parse_env(args.other)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    missing, extra, changed = diff(base, other, args.values)
    has_drift = bool(missing or extra or changed)

    if args.format == "json":
        output = _format_json(
            args.base,
            args.other,
            base,
            other,
            missing,
            extra,
            changed,
            mask=args.mask,
            only_keys=args.only_keys,
        )
    elif args.format == "markdown":
        output = _format_markdown(
            args.base,
            args.other,
            base,
            other,
            missing,
            extra,
            changed,
            mask=args.mask,
            only_keys=args.only_keys,
        )
    else:
        color = _should_use_color(args.no_color)
        output = _format_text(
            args.base,
            args.other,
            base,
            other,
            missing,
            extra,
            changed,
            mask=args.mask,
            only_keys=args.only_keys,
            color=color,
        )

    print(output)
    return 1 if has_drift else 0


if __name__ == "__main__":
    sys.exit(main())
