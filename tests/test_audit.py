import contextlib
import io
import json
import os
import random
import subprocess
import sys
import sysconfig
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from json_shadow_check.cli import main
from json_shadow_check.core import audit_text


class AuditTests(unittest.TestCase):
    def test_nested_occurrences_and_both_locations(self):
        text = '{\n  "items": [{"x": 1, "x": 2, "x": 3}],\n  "x": 0\n}'
        result = audit_text(text)
        self.assertTrue(result["complete"])
        self.assertEqual(len(result["duplicates"]), 2)
        for duplicate in result["duplicates"]:
            self.assertEqual(duplicate["pointer"], "/items/0/x")
            self.assertEqual(text[duplicate["first"]["offset"] :][:3], '"x"')
            self.assertEqual(text[duplicate["repeated"]["offset"] :][:3], '"x"')
            self.assertLess(duplicate["first"]["offset"], duplicate["repeated"]["offset"])
            self.assertEqual(duplicate["object"]["offset"], text.index('{"x"'))

    def test_escaped_names_pointer_and_empty_name(self):
        result = audit_text(r'{"a/b~c":{"":0,"":1}, "a\/b~c":2}')
        self.assertEqual([d["pointer"] for d in result["duplicates"]], ["/a~1b~0c/", "/a~1b~0c"])

    def test_scope_not_global(self):
        self.assertTrue(audit_text('[{"x":1},{"x":2}]')["ok"])
        result = audit_text('{"a":{"x":1,"x":2},"a":{"x":3,"x":4}}')
        self.assertEqual(len(result["duplicates"]), 3)
        nested = [d for d in result["duplicates"] if d["pointer"] == "/a/x"]
        self.assertNotEqual(nested[0]["object"], nested[1]["object"])

    def test_unicode_equivalence_is_decoded_not_normalized(self):
        self.assertEqual(len(audit_text(r'{"\u0061":0,"a":1}')["duplicates"]), 1)
        self.assertTrue(audit_text('{"é":0,"é":1,"A":2,"a":3}')["ok"])
        self.assertTrue(audit_text(r'{"\ud83d\ude00": "😀"}')["ok"])

    def test_unicode_positions_and_crlf(self):
        text = '{\r\n"猫":1,"猫":2}'
        duplicate = audit_text(text)["duplicates"][0]
        self.assertEqual(duplicate["first"], {"line": 2, "column": 1, "offset": 3})
        self.assertEqual(duplicate["repeated"]["column"], 7)

    def test_values_never_appear_in_diagnostics(self):
        result = audit_text('{"private": "CANARY_VALUE", "private": "CANARY_SECOND"}')
        report = json.dumps(result)
        self.assertNotIn("CANARY", report)
        redacted = json.dumps(audit_text('{"private":0,"private":1}', redact_keys=True))
        self.assertNotIn("private", redacted)
        self.assertIn("sha256:", redacted)

    def test_invalid_grammar(self):
        cases = [
            "",
            "[",
            "{",
            "[1,]",
            '{"x":1,}',
            '{"x" 1}',
            "01",
            "-.1",
            "1.",
            "1e",
            "NaN",
            "Infinity",
            "truex",
            "null false",
            "[1 2]",
            '{"x":1 "y":2}',
            '"bad\\q"',
            '"unterminated',
            '"raw\x01"',
            "/*comment*/1",
            "\ufeff{}",
        ]
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaises((ValueError, json.JSONDecodeError)):
                    json.loads(text, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                result = audit_text(text)
                self.assertFalse(result["ok"])
                self.assertFalse(result["complete"])
                self.assertEqual(len(result["errors"]), 1)

    def test_scalar_unicode_policy(self):
        for text in [r'"\ud800"', r'{"\udfff":0}', '"\ud800"']:
            self.assertEqual(audit_text(text)["errors"][0]["code"], "unpaired-surrogate")

    def test_limits_are_explicit_failures(self):
        self.assertTrue(audit_text("[[1]]", max_depth=2)["ok"])
        self.assertEqual(audit_text("[[[1]]]", max_depth=2)["errors"][0]["code"], "depth-limit")
        self.assertEqual(
            audit_text('{"a":0,"a":1,"a":2}', max_findings=1)["errors"][0]["code"], "finding-limit"
        )
        self.assertTrue(audit_text("[" * 128 + "0" + "]" * 128)["ok"])
        for kwargs in ({"max_depth": 0}, {"max_depth": 129}, {"max_findings": 0}):
            with self.assertRaises(ValueError):
                audit_text("{}", **kwargs)

    def test_number_tokens_are_not_converted_or_rounded(self):
        for token in ["-0", "1e9999999", "1234567890" * 1000, "1.2300e-100"]:
            self.assertTrue(audit_text(token)["ok"])

    def test_generated_documents_against_standard_encoder(self):
        rng = random.Random(527)

        def generate(depth):
            if depth == 0:
                return rng.choice([None, True, False, 0, -10, 1.25, 'é/🐱~"\n'])
            if rng.randrange(2):
                return [generate(depth - 1) for _ in range(rng.randrange(5))]
            return {f"k/{i}~": generate(depth - 1) for i in range(rng.randrange(5))}

        for _ in range(200):
            value = generate(4)
            for ascii_only in (True, False):
                encoded = json.dumps(value, ensure_ascii=ascii_only)
                self.assertEqual(json.loads(encoded), value)
                self.assertTrue(audit_text(encoded)["ok"])


class CliTests(unittest.TestCase):
    def invoke(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def test_installed_module_from_unrelated_directory_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "input.json")
            for text, expected in [("{}", 0), ('{"x":1,"x":2}', 1), ("[1,]", 2)]:
                path.write_text(text, encoding="utf-8")
                proc = subprocess.run(
                    [sys.executable, "-m", "json_shadow_check", "--json", str(path)],
                    cwd=folder,
                    text=True,
                    capture_output=True,
                    timeout=10,
                )
                self.assertEqual(proc.returncode, expected, proc.stderr)
                self.assertIn("files", json.loads(proc.stdout))

    def test_file_failures_and_aggregate_status(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, "input.json")
            source.write_bytes(b"\xff")
            code, text = self.invoke([str(source), "--json"])
            self.assertEqual(code, 2)
            self.assertIn("invalid-utf8", text)
            source.write_bytes(b"{}")
            code, text = self.invoke([str(source), "--max-bytes", "1", "--json"])
            self.assertEqual(code, 2)
            self.assertIn("byte-limit", text)
            code, text = self.invoke([str(source), str(source / "missing"), "--json"])
            self.assertEqual(code, 2)
            self.assertEqual(len(json.loads(text)["files"]), 2)

    def test_stdin_and_text_output_escape_control_characters(self):
        stream = io.TextIOWrapper(io.BytesIO(b'{"x":0,"x":1}'), encoding="utf-8")
        with patch("sys.stdin", stream):
            code, text = self.invoke(["-"])
        self.assertEqual(code, 1)
        self.assertIn("first at 1:2", text)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, "good.json")
            source.write_text("{}", encoding="utf-8")
            self.assertIn("OK", self.invoke([str(source)])[1])
            source.write_text("[1,]", encoding="utf-8")
            self.assertIn("expected-value", self.invoke([str(source)])[1])

    def test_arg_validation(self):
        for argv in [["-", "-"], ["-", "--max-depth", "0"], ["-", "--max-bytes", "x"]]:
            with (
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as exit_info,
            ):
                main(argv)
            self.assertEqual(exit_info.exception.code, 2)

    def test_console_entrypoint_exists(self):
        command = Path(sysconfig.get_path("scripts")) / (
            "json-shadow-check.exe" if os.name == "nt" else "json-shadow-check"
        )
        proc = subprocess.run(
            [str(command), "--version"], text=True, capture_output=True, timeout=10
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "0.1.0")
