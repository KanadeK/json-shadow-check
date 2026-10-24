# json-shadow-check

Find every repeated JSON member name **before a parser silently overwrites it**.
Reports include a JSON Pointer, both key locations, and the containing object's
location. Member values and source excerpts are never printed. Runs offline with
Python 3.10+ and no runtime dependencies.

## Install and try

```sh
git clone https://github.com/KanadeK/json-shadow-check.git
cd json-shadow-check
python -m venv .venv
# POSIX: . .venv/bin/activate
# PowerShell: .venv/Scripts/Activate.ps1
python -m pip install .
json-shadow-check examples/clean.json
json-shadow-check examples/shadowed.json --json
```

The clean example exits 0. The second exits 1 and reports `/service/timeout`:
first key at line 3, column 5; repeated key at line 4, column 5. These are
synthetic examples. Installation is from source or a GitHub Release wheel;
this project is not currently published to PyPI.

```sh
json-shadow-check settings.json package.json --json --redact-keys
python -m json_shadow_check settings.json
```

Use `-` once to read UTF-8 JSON from stdin. Only explicit files are read;
there is no directory discovery, rewriting or automatic repair. A pre-commit
hook is provided in `.pre-commit-hooks.yaml`.

## Contract and output

- Exit **0**: all inputs fully walked with no duplicates.
- Exit **1**: at least one duplicate, no parse/read/limit failures.
- Exit **2**: invalid input, incomplete walk, I/O error or invalid arguments.

`--json` emits schema version 1 with `ok` and a `files` array. Each file has
`complete`, `duplicates`, and `errors`. `complete` means the entire document
was successfully walked; duplicates still make `ok` false. Every repeated
occurrence points back to the first member in the **same object**. `object`
disambiguates repeated parent objects which share a JSON Pointer. Locations use
one-based lines/columns and zero-based Unicode code-point offsets, not byte
offsets. CRLF counts as one line break; tabs count as one column.

Names are decoded before comparison, so `"a"` and `"\u0061"` collide. Case and
Unicode normalization are preserved; `"A"` and `"a"` are distinct. JSON Pointer
escaping follows RFC 6901. Empty names and arrays are supported. Numbers are
validated lexically without float conversion or integer rounding.

Default limits: 8 MiB/file, 128 nested containers, 1,000 duplicate occurrences
per file. Flags `--max-bytes` (up to 64 MiB), `--max-depth` (up to 128), and
`--max-findings` (up to 100,000) adjust them. A limit always produces exit 2;
an incomplete scan can never pass. UTF-8 BOMs, unpaired surrogate escapes,
NaN/Infinity, comments, trailing commas and concatenated documents are rejected.

## Privacy and limits

Reports contain supplied filenames and member names through their JSON Pointers.
`--redact-keys` replaces object-name components with full SHA-256 digests; array
indices and locations remain visible. Hashes are deterministic and do **not**
anonymize guessable names. Neither output mode prints values, including on parse
failure. Reports should still be treated as potentially sensitive.

Duplicate names are permitted by the JSON grammar but discouraged by
[RFC 8259](https://www.rfc-editor.org/rfc/rfc8259.html#section-4). This is an
interoperability gate, not a JSON Schema validator, JSON5 parser or security
certification. It reads each bounded document into memory and stops at the first
syntax/Unicode/limit error. Findings before that error are partial.

Why a separate tool: Python's `object_pairs_hook` can detect a duplicate but
does not retain source positions; `jsonchecker` and `dupkeys` cover basic checks.
This tool focuses on all occurrences, both positions, object scope, JSON output
and value-free diagnostics. [Seldaek/jsonlint](https://github.com/Seldaek/jsonlint)
is an established option for PHP projects. See [design](docs/design.md).

## Development and removal

```sh
python -m unittest discover -s tests -v
python -m pip uninstall json-shadow-check
```

Tests require an installed package (`python -m pip install -e .` during
development). No application state is created. Deactivate and remove the virtual
environment if no longer needed. CI tests Windows/Linux with Python 3.10, 3.13
and 3.14 and performs lint, coverage and package builds.

## 中文说明

此工具在 JSON 被普通解析器覆盖重复字段之前，定位每一次重复键，报告 JSON Pointer、
首次与重复位置以及所属对象。默认不输出字段值或源码片段；`--redact-keys` 可哈希键名。
适合配置审查与 CI。离线运行、无运行时依赖，不会修复或改写输入文件。
退出码 0 表示通过，1 表示重复键，2 表示解析、读取或资源限制错误。

MIT · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
