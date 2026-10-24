"""Command-line interface; one structured result covers all explicit inputs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import audit_text


def bounded_int(low: int, high: int):
    def parse(value: str) -> int:
        number = int(value)
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"must be between {low} and {high}")
        return number

    return parse


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Find repeated JSON members and both source positions; values stay private."
    )
    parser.add_argument("files", nargs="+", help="explicit UTF-8 JSON paths; '-' reads stdin once")
    parser.add_argument("--json", action="store_true", help="emit versioned JSON instead of text")
    parser.add_argument(
        "--redact-keys", action="store_true", help="hash object names in JSON Pointers"
    )
    parser.add_argument(
        "--max-bytes", type=bounded_int(1, 64 * 1024 * 1024), default=8 * 1024 * 1024
    )
    parser.add_argument("--max-depth", type=bounded_int(1, 128), default=128)
    parser.add_argument("--max-findings", type=bounded_int(1, 100_000), default=1000)
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    if args.files.count("-") > 1:
        parser.error("stdin may only be used once")
    results = []
    for name in args.files:
        try:
            if name == "-":
                raw = sys.stdin.buffer.read(args.max_bytes + 1)
            else:
                with Path(name).open("rb") as source:
                    raw = source.read(args.max_bytes + 1)
            if len(raw) > args.max_bytes:
                raise ValueError("byte-limit")
            result = audit_text(
                raw.decode("utf-8"),
                redact_keys=args.redact_keys,
                max_depth=args.max_depth,
                max_findings=args.max_findings,
            )
        except (OSError, UnicodeError, ValueError) as error:
            code = "unreadable-input" if isinstance(error, OSError) else "invalid-utf8"
            if isinstance(error, ValueError) and not isinstance(error, UnicodeError):
                code = "byte-limit"
            result = {"ok": False, "complete": False, "duplicates": [], "errors": [{"code": code}]}
        results.append({"source": name, **result})
    report = {"schema_version": 1, "ok": all(r["ok"] for r in results), "files": results}
    if args.json:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    else:
        for result in results:
            source = json.dumps(result["source"], ensure_ascii=True)
            for duplicate in result["duplicates"]:
                first, repeated = duplicate["first"], duplicate["repeated"]
                pointer = json.dumps(duplicate["pointer"], ensure_ascii=True)
                print(
                    f"{source}:{repeated['line']}:{repeated['column']}: duplicate {pointer}; "
                    f"first at {first['line']}:{first['column']}"
                )
            for error in result["errors"]:
                loc = error.get("location", {})
                print(f"{source}:{loc.get('line', 0)}:{loc.get('column', 0)}: {error['code']}")
            if result["ok"]:
                print(f"{source}: OK")
    if any(r["errors"] for r in results):
        return 2
    return 0 if report["ok"] else 1
