# Contributing

Start with the [build instructions](README.md#building). Work on Linux x86-64
with AVX2. Run the following from the project root.

```sh
python3 -m unittest discover -s tests
scripts/rattle.sh prove
scripts/rattle.sh test 'qoi*'
scripts/rattle.sh test --strict
```

For a compatibility change, include a minimal generated input, exact
arguments, reference version, expected exit status and expected output.
Use redistributable fixtures and document their origin. Keep private media
and absolute local paths out of commits. Add a regression to the relevant
group in [compare.py](tests/compare.py) or a focused standalone check.

For a proof change, state the property in plain language in
[VERIFICATION.md](VERIFICATION.md), document exclusions and link the
production caller. Retain proof checking on all targets. Use a fresh
local cache when switching trust boundaries.

Keep the programs independent of FFmpeg libraries. Record any external
tables, specifications and license obligations in [THIRD_PARTY.md](THIRD_PARTY.md).
Contributions to the original code are under Apache-2.0.
