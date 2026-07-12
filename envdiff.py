#!/usr/bin/env python3
"""Diff two .env files: missing keys, extra keys, changed values.

Exits non-zero on any drift, so it works as a CI/pre-deploy check:
`envdiff.py .env.example .env || exit 1`.
"""

import argparse
import sys


def parse_env(path):
    values = {}
    with open(path) as f:
        for lineno, raw_line in enumerate(f, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                print(f"warning: {path}:{lineno}: skipping line with no '=': {raw_line!r}", file=sys.stderr)
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            values[key] = value
    return values


def diff(base, other, check_values):
    base_keys = set(base)
    other_keys = set(other)

    missing = sorted(base_keys - other_keys)   # in base, not in other
    extra = sorted(other_keys - base_keys)     # in other, not in base
    changed = []
    if check_values:
        for key in sorted(base_keys & other_keys):
            if base[key] != other[key]:
                changed.append(key)

    return missing, extra, changed


def main(argv=None):
    parser = argparse.ArgumentParser(description="Diff two .env files: missing/extra keys, optionally changed values.")
    parser.add_argument("base", help="the reference file, e.g. .env.example")
    parser.add_argument("other", help="the file to check against base, e.g. .env")
    parser.add_argument("--values", action="store_true", help="also report keys present in both with different values")
    args = parser.parse_args(argv)

    base = parse_env(args.base)
    other = parse_env(args.other)
    missing, extra, changed = diff(base, other, args.values)

    if not missing and not extra and not changed:
        print("no drift")
        return 0

    if missing:
        print(f"missing from {args.other} (present in {args.base}):")
        for key in missing:
            print(f"  {key}")
    if extra:
        print(f"extra in {args.other} (not in {args.base}):")
        for key in extra:
            print(f"  {key}")
    if changed:
        print(f"different values (present in both):")
        for key in changed:
            print(f"  {key}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
