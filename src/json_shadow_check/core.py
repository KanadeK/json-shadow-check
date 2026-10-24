"""A bounded JSON grammar walk that keeps member occurrences before DOM collapse."""

from __future__ import annotations

import hashlib
import re
from bisect import bisect_right
from json import JSONDecodeError
from json.decoder import scanstring

NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
SPACE = re.compile(r"[ \t\r\n]*")


class AuditFailure(Exception):
    """A fixed diagnostic, deliberately without source excerpts or values."""

    def __init__(self, code: str, offset: int):
        self.code = code
        self.offset = offset


class Walker:
    def __init__(self, text: str, redact_keys: bool, max_depth: int, max_findings: int):
        self.text = text
        self.redact_keys = redact_keys
        self.max_depth = max_depth
        self.max_findings = max_findings
        self.offset = 0
        self.lines = [0] + [i + 1 for i, char in enumerate(text) if char == "\n"]
        self.duplicates: list[dict] = []

    def location(self, offset: int) -> dict:
        line = bisect_right(self.lines, offset)
        return {"line": line, "column": offset - self.lines[line - 1] + 1, "offset": offset}

    def skip(self) -> None:
        self.offset = SPACE.match(self.text, self.offset).end()

    def fail(self, code: str) -> None:
        raise AuditFailure(code, self.offset)

    def string(self) -> str:
        start = self.offset
        try:
            value, self.offset = scanstring(self.text, self.offset + 1, True)
        except JSONDecodeError as error:
            raise AuditFailure("invalid-string", error.pos) from None
        if any(0xD800 <= ord(char) <= 0xDFFF for char in value):
            raise AuditFailure("unpaired-surrogate", start)
        return value

    def component(self, key: str) -> str:
        if self.redact_keys:
            return "sha256:" + hashlib.sha256(key.encode("utf-8")).hexdigest()
        return key.replace("~", "~0").replace("/", "~1")

    def value(self, path: tuple[str, ...], depth: int) -> None:
        self.skip()
        if self.offset >= len(self.text):
            self.fail("expected-value")
        char = self.text[self.offset]
        if char in "{[":
            if depth >= self.max_depth:
                self.fail("depth-limit")
            if char == "{":
                self.object(path, depth + 1)
            else:
                self.array(path, depth + 1)
        elif char == '"':
            self.string()
        elif char == "-" or char in "0123456789":
            match = NUMBER.match(self.text, self.offset)
            if match is None:
                self.fail("invalid-number")
            self.offset = match.end()
        else:
            for literal in ("true", "false", "null"):
                if self.text.startswith(literal, self.offset):
                    self.offset += len(literal)
                    return
            self.fail("expected-value")

    def object(self, path: tuple[str, ...], depth: int) -> None:
        object_offset = self.offset
        seen: dict[str, int] = {}
        self.offset += 1
        self.skip()
        if self.text[self.offset : self.offset + 1] == "}":
            self.offset += 1
            return
        while True:
            self.skip()
            if self.text[self.offset : self.offset + 1] != '"':
                self.fail("expected-member-name")
            key_offset = self.offset
            key = self.string()
            child_path = (*path, self.component(key))
            self.skip()
            if self.text[self.offset : self.offset + 1] != ":":
                self.fail("expected-colon")
            if key in seen:
                if len(self.duplicates) >= self.max_findings:
                    self.fail("finding-limit")
                self.duplicates.append(
                    {
                        "pointer": "/" + "/".join(child_path),
                        "first": self.location(seen[key]),
                        "repeated": self.location(key_offset),
                        "object": self.location(object_offset),
                    }
                )
            else:
                seen[key] = key_offset
            self.offset += 1
            self.value(child_path, depth)
            self.skip()
            char = self.text[self.offset : self.offset + 1]
            if char == "}":
                self.offset += 1
                return
            if char != ",":
                self.fail("expected-object-separator")
            self.offset += 1

    def array(self, path: tuple[str, ...], depth: int) -> None:
        self.offset += 1
        self.skip()
        if self.text[self.offset : self.offset + 1] == "]":
            self.offset += 1
            return
        index = 0
        while True:
            self.value((*path, str(index)), depth)
            index += 1
            self.skip()
            char = self.text[self.offset : self.offset + 1]
            if char == "]":
                self.offset += 1
                return
            if char != ",":
                self.fail("expected-array-separator")
            self.offset += 1


def audit_text(
    text: str, *, redact_keys: bool = False, max_depth: int = 128, max_findings: int = 1000
) -> dict:
    """Return occurrences and diagnostics; never return member values.

    ``complete`` means the entire document was successfully walked. Duplicate
    members are a policy failure, not a claim that the JSON grammar forbids them.
    Offsets are zero-based Unicode code points, lines/columns are one-based.
    """
    if not 1 <= max_depth <= 128 or not 1 <= max_findings <= 100_000:
        raise ValueError("limits must be within documented bounds")
    walker = Walker(text, redact_keys, max_depth, max_findings)
    errors = []
    try:
        walker.value((), 0)
        walker.skip()
        if walker.offset != len(text):
            walker.fail("trailing-content")
    except AuditFailure as error:
        errors.append({"code": error.code, "location": walker.location(error.offset)})
    return {
        "ok": not errors and not walker.duplicates,
        "complete": not errors,
        "duplicates": walker.duplicates,
        "errors": errors,
    }
