#!/usr/bin/env python3
"""Command-line tools for the Funny compiler project."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "HW4_IR"))

import cfg
import ir
import opt

from funny_jvm import BuildError, class_name, compile_to
from funny_semantic import Checker
from funny_syntax import Diagnostic, Parser, ast_data, tokenize
from funny_tac import lower


def arguments():
    parser = argparse.ArgumentParser(description="Funny to JVM compiler")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("tokens", "ast", "desugar", "check", "tac", "cfg", "opt", "compile", "run"):
        sub = stages.add_parser(stage)
        sub.add_argument("source", type=Path)
        if stage in ("cfg", "opt", "compile", "run"):
            sub.add_argument("--opt", default="none" if stage == "cfg" else "const,dce",
                             help="optimization passes: const,dce, none or all")
        if stage in ("compile", "run"):
            sub.add_argument("-o", "--output", type=Path, default=HERE / "build")
            sub.add_argument("--class-name")
        if stage == "run":
            sub.add_argument("--entry")
            sub.add_argument("--args", nargs=argparse.REMAINDER, default=[],
                             help="program arguments; this option goes last")
    return parser.parse_args()


def flags(value):
    names = opt.parse_flags(value)
    if value.strip() == "all":
        return ["const", "dce"]
    if any(name not in ("const", "dce") for name in names):
        raise BuildError("project optimization passes are const and dce")
    return names


def dump(tree):
    print(json.dumps(ast_data(tree), ensure_ascii=False, indent=2))


def command(args):
    source = args.source.read_text(encoding="utf-8")
    tokens = tokenize(source)
    if args.stage == "tokens":
        for token in tokens:
            print(f"{token.line}:{token.col} {token.kind} {json.dumps(token.lexeme)}")
        return 0
    tree = Parser(tokens).program()
    if args.stage == "desugar":
        dump(tree)
        return 0
    Checker(tree).check()
    if args.stage == "ast":
        dump(tree)
        return 0
    if args.stage == "check":
        print(f"OK ({len(tree)} function(s))")
        return 0
    program = lower(tree)
    if args.stage != "tac":
        enabled = flags(args.opt)
        if enabled:
            program = opt.optimize(program, enabled)
    if args.stage in ("tac", "opt"):
        print(ir.program_to_text(program), end="")
        return 0
    if args.stage == "cfg":
        print(cfg.program_cfg_text([cfg.build_cfg(func) for func in program.functions]), end="")
        return 0
    name = class_name(args.source, args.class_name)
    artifact = compile_to(program, name, args.output)
    if args.stage == "compile":
        print(artifact)
        return 0

    java = shutil.which("java")
    if java is None:
        raise BuildError("java not found; install a JVM (8 or newer)")
    classpath = os.pathsep.join(map(str, (artifact.parent, artifact.parent / "funny-runtime.jar")))
    entry = ["--entry", args.entry] if args.entry else []
    return subprocess.run([java, "-cp", classpath, name, *entry, *args.args]).returncode


def main():
    args = arguments()
    try:
        return command(args)
    except (Diagnostic, BuildError, OSError, ValueError) as error:
        print(f"{args.source}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
