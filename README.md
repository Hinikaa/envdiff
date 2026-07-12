# envdiff

Diff two `.env` files: missing keys, extra keys, and optionally changed
values. Exits non-zero on drift, so it works as a CI or pre-deploy check.

## Usage

```
python3 envdiff.py <base.env> <other.env> [--values]
```

`--values` also reports keys present in both files with different values
(off by default -- most of the time you're checking your `.env` has every
key `.env.example` declares, not that the values match, since real values
are supposed to differ from the example).

## Example

```
$ python3 envdiff.py .env.example .env
missing from .env (present in .env.example):
  STRIPE_WEBHOOK_SECRET

$ echo $?
1
```

## CI usage

```
python3 envdiff.py .env.example .env || exit 1
```

## Notes

- Handles `#` comments, blank lines, and single/double-quoted values the
  way `.env` files typically write them.
- Lines without an `=` are skipped with a warning to stderr rather than
  aborting the whole diff.

## License

MIT, see `LICENSE`.
