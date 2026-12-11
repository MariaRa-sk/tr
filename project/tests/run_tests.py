#!/usr/bin/env python3
"""Compare project compiler outputs with the checked-in fixtures."""

import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent
EXPECTED = TESTS / "expected"
JVM_CASES = json.loads((EXPECTED / "jvm.json").read_text(encoding="utf-8"))
COURSE = ROOT / "vendor" / "tvdsl"
COURSE_CASES = json.loads((EXPECTED / "course.json").read_text(encoding="utf-8"))
CLASS_NAMES = {"sqrt": "Sqrt", "reverse": "Reverse", "tuples": "Tuples",
               "runtime": "Runtime"}


def invoke(*args):
    return subprocess.run(list(map(str, args)), text=True, capture_output=True,
                          timeout=30, cwd=ROOT.parent)


def compiler(*args):
    return invoke(sys.executable, "-B", ROOT / "funny.py", *args)


class CompilerTests(unittest.TestCase):
    def assert_ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_t0_golden_dumps(self):
        for stage in ("tokens", "ast", "desugar"):
            with self.subTest(stage=stage):
                actual = self.assert_ok(compiler(stage, TESTS / "frontend.funny"))
                expected = (EXPECTED / f"frontend.{stage}").read_text(encoding="utf-8")
                self.assertEqual(actual, expected)

    def test_t0_lexical_and_syntax_errors(self):
        sources = (
            ("main() returns r: int {\n    r = @;\n}", "2:9: lexer: unexpected character"),
            ("main() returns r: int {\n    r = (1 + );\n}", "2:14: parser: expected expression"),
            ("main() returns r: int {\n    r = 1\n}", "3:1: parser: expected ';'"),
            ("main() returns r: int {\n    r = 2147483648;\n}", "2:9: parser: integer literal out of int32 range"),
        )
        self.check_errors(sources)

    def test_t1_semantic_errors(self):
        sources = (
            ("main(a: int) returns r: int {\n    a = 1;\n    r = a;\n}",
             "2:5: semantic: cannot assign to parameter 'a'"),
            ("main(a: int[]) returns r: int[] {\n    a[0] = 2;\n    r = a;\n}",
             "2:5: semantic: cannot assign to parameter 'a'"),
            ("main() returns r: int {\n    r = true;\n}", "2:5: semantic: expected int, got bool"),
            ("main() returns r: int {\n    r = missing;\n}", "2:9: semantic: unknown variable 'missing'"),
            ("main(a: int[]) returns r: int {\n    r = a[true];\n}", "2:11: semantic: expected int, got bool"),
            ("main(a: int) returns r: int {\n    if (a > 0) { r = 1; }\n}",
             "1:1: semantic: result 'r' may be unassigned"),
            ("p() returns x: int, y: int { x = 1; y = 2; }\nmain() returns r: int {\n    r = p();\n}",
             "3:5: semantic: expected 1 value(s), got 2"),
            ("main() returns r: int {\n    r = 1;\n    r = false;\n}",
             "3:5: semantic: expected int, got bool"),
        )
        self.check_errors(sources)

    def check_errors(self, cases):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "negative.funny"
            for text, expected in cases:
                with self.subTest(expected=expected):
                    source.write_text(text, encoding="utf-8")
                    result = compiler("check", source)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn(expected, result.stderr)

    def test_t1_cfg_and_optimizations(self):
        sqrt = ROOT / "examples" / "sqrt.funny"
        graph = self.assert_ok(compiler("cfg", sqrt))
        self.assertIn("function main:", graph)
        self.assertNotIn("function minus:", graph)
        sqrt_ast = json.loads(self.assert_ok(compiler("ast", sqrt)))
        self.assertIn("predicate", next(node for node in sqrt_ast if node["name"] == "minus"))
        self.assertIn("true", graph)
        unoptimized = self.assert_ok(compiler("tac", TESTS / "runtime.funny"))
        optimized = self.assert_ok(compiler("opt", TESTS / "runtime.funny"))
        self.assertIn("discarded = 8", unoptimized)
        self.assertNotIn("discarded = 8", optimized)
        self.assertIn("return 17", optimized)
        tree = json.loads(self.assert_ok(compiler("ast", TESTS / "runtime.funny")))
        alias = next(function for function in tree if function["name"] == "alias")
        self.assertEqual(alias["slot_types"]["old"], "array<int>")

    def test_final_jvm_cases(self):
        with tempfile.TemporaryDirectory() as work:
            for name, cases in JVM_CASES.items():
                source = TESTS / "runtime.funny" if name == "runtime" else ROOT / "examples" / f"{name}.funny"
                for optimization in ("none", "const,dce"):
                    target = Path(work) / name / optimization
                    with self.subTest(program=name, opt=optimization):
                        artifact = Path(self.assert_ok(
                            compiler("compile", source, "-o", target, "--opt", optimization)
                        ).strip())
                        magic, minor, major = struct.unpack(">IHH", artifact.read_bytes()[:8])
                        self.assertEqual((magic, minor, major), (0xCAFEBABE, 0, 52))
                        runtime = target / "funny-runtime.jar"
                        with ZipFile(runtime) as jar:
                            self.assertIn("ImmutableIntArray.class", jar.namelist())
                        self.assertEqual(runtime.read_bytes(),
                                         (COURSE / "runtime" / runtime.name).read_bytes())
                        classpath = os.pathsep.join(map(str, (target, runtime)))
                        if name == "tuples":
                            abi = self.assert_ok(invoke("javap", "-s", "-classpath", classpath, "Tuples"))
                            self.assertIn("(II)[I", abi)
                        if name == "runtime":
                            abi = self.assert_ok(invoke("javap", "-s", "-classpath", classpath, "Runtime"))
                            self.assertIn("(LImmutableIntArray;)LImmutableIntArray;", abi)
                            self.assertIn("static int class(int);", abi)
                            self.check_array_copy(target, classpath)
                        for entry, args, expected in cases:
                            with self.subTest(entry=entry, args=args):
                                result = invoke("java", "-cp", classpath, CLASS_NAMES[name], "--entry", entry, *args)
                                if expected.endswith("Exception"):
                                    self.assertNotEqual(result.returncode, 0)
                                    self.assertIn(f"java.lang.{expected}", result.stderr)
                                else:
                                    self.assertEqual(self.assert_ok(result).strip(), expected)

    def check_array_copy(self, target, classpath):
        source = target / "CopyProbe.java"
        source.write_text(
            """public final class CopyProbe {
    public static void main(String[] args) {
        ImmutableIntArray input = ImmutableIntArray.of(7);
        ImmutableIntArray result = Runtime.copyOnly(input);
        if (input == result || result.length() != 1 || result.get(0) != 7) {
            throw new AssertionError("array assignment did not preserve a separate copy");
        }
    }
}
""", encoding="utf-8")
        self.assert_ok(invoke("javac", "--release", "8", "-cp", classpath, "-d", target, source))
        self.assert_ok(invoke("java", "-cp", classpath, "CopyProbe"))

    def test_course_examples(self):
        examples = COURSE / "examples"
        self.assertEqual(set(COURSE_CASES), {path.relative_to(examples).as_posix()
                                            for path in examples.rglob("*.funny")})
        with tempfile.TemporaryDirectory() as work:
            for index, (relative_path, case) in enumerate(COURSE_CASES.items()):
                source = examples / relative_path
                with self.subTest(source=relative_path):
                    if "diagnostic" in case:
                        result = compiler("check", source)
                        self.assertEqual(result.returncode, 1)
                        self.assertIn(case["diagnostic"], result.stderr)
                        continue
                    target = Path(work) / str(index)
                    self.assert_ok(compiler("compile", source, "-o", target, "--class-name", "CourseExample"))
                    classpath = os.pathsep.join(map(str, (target, target / "funny-runtime.jar")))
                    for entry, args, expected in case["runs"]:
                        result = invoke("java", "-cp", classpath, "CourseExample", "--entry", entry, *args)
                        self.assertEqual(self.assert_ok(result).strip(), expected)

    def test_run_cli(self):
        with tempfile.TemporaryDirectory() as work:
            result = compiler("run", ROOT / "examples" / "sqrt.funny", "-o", work, "--args", "81")
            self.assertEqual(self.assert_ok(result).strip(), "9")


if __name__ == "__main__":
    unittest.main(verbosity=2)
