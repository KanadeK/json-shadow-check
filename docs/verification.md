# Verification for v0.1.0

Executed locally on 2026-10-24 with Windows and Python 3.13.16:

- 16 unittest cases passed, including real subprocess/console CLI invocations.
- coverage.py reported 99% total statement/branch coverage (188/190 statements;
  entrypoint subprocess execution is tested but not included in that process's coverage).
- Ruff 0.17.2 lint and format checks passed.
- Built an sdist and a universal wheel; built the wheel from the sdist.
- Installed the wheel into a new virtual environment with `--no-index --no-deps`;
  all 16 tests and `pip check` passed there. Package metadata has no runtime requirements.
- Executed README clean and duplicate examples, plus stdin/redacted output;
  observed exit codes 0, 1 and 1 respectively, and checked the documented positions.
- An additional seeded run compared 10,000 generated JSON-like strings against
  Python's standard JSON parser (seed 73491). Acceptance agreed for all generated
  cases. This is useful differential testing, not a proof of grammar correctness.
- A 2,097,174-byte synthetic document returned the expected single duplicate.

Review improved deeply nested path handling to keep path components until a
finding is emitted, and fixed console discovery to use the interpreter's scripts
directory across both normal and virtual-environment installations. Diagnostics
were checked with synthetic secret values and did not expose them.

GitHub CI independently runs Windows/Linux on Python 3.10, 3.13 and 3.14. The
[Actions page](https://github.com/KanadeK/json-shadow-check/actions) is the source
of truth for remote checks. Local results above do not claim any unexecuted platform.

Limits: not a streaming parser, not a schema validator; first syntax/policy error
halts the walk; exact names only; no automatic input rewriting or repair.
