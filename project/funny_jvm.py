"""Generate Java 8 bytecode from TAC via javac."""

import json
import re
import shutil
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import cfg
import ir
from funny_types import BOOL, INT

from funny_semantic import TupleType
from funny_syntax import INT_ARRAY


ROOT = Path(__file__).resolve().parent
RUNTIME = "ImmutableIntArray"
RUNTIME_JAR = ROOT / "vendor" / "tvdsl" / "runtime" / "funny-runtime.jar"
JAVA_KEYWORDS = set("""
abstract assert boolean break byte case catch char class const continue default do double
else enum extends final finally float for goto if implements import instanceof int
interface long native new package private protected public return short static strictfp
super switch synchronized this throw throws transient try void volatile while true false null _
""".split())


class BuildError(Exception):
    pass


def class_name(path, override):
    name = override
    if name is None:
        pieces = re.findall(r"[A-Za-z0-9]+", path.stem)
        name = "".join(piece[0].upper() + piece[1:] for piece in pieces) or "FunnyProgram"
        if name[0].isdigit():
            name = "Funny" + name
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name) or name in JAVA_KEYWORDS | {"java", RUNTIME}:
        raise BuildError(f"invalid JVM class name: {name!r}")
    return name


def java_type(typ):
    if typ == INT:
        return "int"
    if typ == BOOL:
        return "boolean"
    if typ == INT_ARRAY:
        return RUNTIME
    if isinstance(typ, TupleType):
        return "int[]"
    raise AssertionError(f"unsupported JVM type {typ}")


def method_name(name):
    if name in JAVA_KEYWORDS or name in {"java", "funny"}:
        return "funny$" + name
    return name


class Method:
    def __init__(self, func):
        self.func = func
        self.slots = {local.name: f"v{index}" for index, local in enumerate(func.locals)}
        self.lines = []
        self.pending = []

    def op(self, operand):
        if isinstance(operand, ir.Const):
            if operand.type == BOOL:
                return "true" if operand.value else "false"
            return str(operand.value)
        return self.slots[operand.name]

    def assign(self, dst, expression):
        self.lines.append(f"          {self.op(dst)} = {expression};")

    def binary(self, operation, left, right):
        a, b = self.op(left), self.op(right)
        if operation == "/":
            return f"$divide({a}, {b})"
        if operation in ("==", "!=") and left.type == INT_ARRAY:
            sign = "!" if operation == "!=" else ""
            return f"{sign}$arrayEquals({a}, {b})"
        op = {"and": "&&", "or": "||"}.get(operation, operation)
        return f"({a} {op} {b})"

    def jump(self, target):
        self.lines.append(f"          pc = {target};")
        self.lines.append("          continue dispatch;")

    def instruction(self, ins, labels, index):
        if isinstance(ins, ir.Copy):
            self.assign(ins.dst, self.op(ins.src))
        elif isinstance(ins, ir.BinOp):
            self.assign(ins.dst, self.binary(ins.op, ins.left, ins.right))
        elif isinstance(ins, ir.UnOp):
            value = self.op(ins.arg)
            source = f"{value}.length()" if ins.op == "length" else (
                f"!({value})" if ins.op == "not" else f"-({value})"
            )
            self.assign(ins.dst, source)
        elif isinstance(ins, ir.ALoad):
            base, offset = self.op(ins.array), self.op(ins.index)
            source = f"{base}.get({offset})" if ins.array.type == INT_ARRAY else f"{base}[{offset}]"
            self.assign(ins.dst, source)
        elif isinstance(ins, ir.Param):
            self.pending.append(self.op(ins.arg))
        elif isinstance(ins, ir.Call):
            assert len(self.pending) == ins.nargs
            arguments = ", ".join(self.pending)
            if ins.func == "$with":
                source, offset, value = self.pending
                expression = f"{source}.with({offset}, {value})"
            elif ins.func == "$array":
                expression = f"{RUNTIME}.of({arguments})"
            elif ins.func == "$copy_array":
                expression = f"$copyArray({arguments})"
            elif ins.func == "$tuple":
                expression = "new int[] {" + arguments + "}"
            else:
                expression = f"{method_name(ins.func)}({arguments})"
            self.assign(ins.dst, expression)
            self.pending.clear()
        elif isinstance(ins, ir.Cond):
            condition = self.binary(ins.relop, ins.left, ins.right)
            self.jump(f"{condition} ? {labels[ins.target]} : {index + 1}")
        elif isinstance(ins, ir.Goto):
            self.jump(labels[ins.target])
        elif isinstance(ins, ir.Return):
            self.lines.append(f"          return {self.op(ins.value)};")
        elif not isinstance(ins, ir.Label):
            raise AssertionError(f"unsupported instruction {type(ins).__name__}")

    def generate(self):
        func = self.func
        parameters = ", ".join(f"{java_type(p.type)} {self.op(p)}" for p in func.params)
        self.lines.append(
            f"  public static {java_type(func.result.type)} {method_name(func.name)}({parameters}) {{"
        )
        for local in func.locals:
            if local.kind != "param":
                initial = {INT: "0", BOOL: "false"}.get(local.type, "null")
                if local.type == INT_ARRAY and local.kind != "temp":
                    initial = f"{RUNTIME}.of()"
                self.lines.append(f"    {java_type(local.type)} {self.slots[local.name]} = {initial};")
        self.lines.extend(["    int pc = 0;", "    dispatch: for (;;) {", "      switch (pc) {"])

        graph = cfg.build_cfg(func)
        labels = {ins.name: block.index for block in graph.blocks
                  for ins in block.instrs if isinstance(ins, ir.Label)}
        for block in graph.blocks:
            self.lines.append(f"        case {block.index}: {{")
            for ins in block.instrs:
                self.instruction(ins, labels, block.index)
            assert not self.pending
            if not block.instrs[-1].is_jump():
                self.jump(block.index + 1)
            self.lines.append("        }")
        self.lines.extend([
            '        default: throw new java.lang.IllegalStateException("unknown block " + pc);',
            "      }", "    }", "  }",
        ])
        return self.lines


def dispatcher(functions):
    if not functions:
        return []
    names = {func.name for func in functions}
    default = "main" if "main" in names else functions[0].name
    lines = [
        "  public static void main(java.lang.String[] args) {",
        f"    java.lang.String function = {json.dumps(default)};",
        "    int start = 0;",
        '    if (args.length > 0 && args[0].equals("--entry")) {',
        '      if (args.length < 2) throw new java.lang.IllegalArgumentException("missing entry name");',
        "      function = args[1];",
        "      start = 2;",
        "    }",
        "    switch (function) {",
    ]
    converter = {
        INT: "java.lang.Integer.parseInt",
        BOOL: "$parseBool",
        INT_ARRAY: "$parseArray",
    }
    for func in functions:
        name = json.dumps(func.name)
        args = ", ".join(f"{converter[param.type]}(args[start + {index}])"
                         for index, param in enumerate(func.params))
        result = f"{method_name(func.name)}({args})"
        if isinstance(func.result.type, TupleType):
            result = f"java.util.Arrays.toString({result})"
        elif func.result.type == INT_ARRAY:
            result = f"$formatArray({result})"
        lines.extend([
            f"      case {name}:",
            f"        $expectArity(function, {len(func.params)}, args.length - start);",
            f"        java.lang.System.out.println({result});",
            "        return;",
        ])
    lines.extend([
        '      default: throw new java.lang.IllegalArgumentException("unknown entry " + function);',
        "    }", "  }",
    ])
    return lines


def java_source(program, name):
    lines = [f"public final class {name} {{"]
    for func in program.functions:
        lines.extend(Method(func).generate())
        lines.append("")
    lines.extend(dispatcher(program.functions))
    lines.append("")
    launcher = (ROOT / "runtime" / "launcher.java.inc").read_text(encoding="utf-8")
    lines.extend(launcher.splitlines())
    lines.append("}")
    return "\n".join(lines) + "\n"


def javac(args):
    tool = shutil.which("javac")
    if tool is None:
        raise BuildError("javac not found; install a JDK (11 or newer)")
    proc = subprocess.run([tool, "--release", "8", "-encoding", "UTF-8", *map(str, args)],
                          capture_output=True, text=True)
    if proc.returncode:
        raise BuildError(proc.stderr.strip() or "javac failed")


def restore_method_names(artifact, functions):
    """Restore identifiers that javac needed escaped in Java source."""
    names = {method_name(func.name).encode(): func.name.encode()
             for func in functions if method_name(func.name) != func.name}
    if not names:
        return
    data = artifact.read_bytes()
    pool_count = struct.unpack_from(">H", data, 8)[0]
    widths = {3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 9: 4, 10: 4,
              11: 4, 12: 4, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2}
    parts = [data[:10]]
    index, start = 1, 10
    while index < pool_count:
        tag = data[start]
        if tag == 1:  # CONSTANT_Utf8
            length = struct.unpack_from(">H", data, start + 1)[0]
            end = start + 3 + length
            value = data[start + 3:end]
            if value in names:
                replacement = names[value]
                parts.append(struct.pack(">BH", tag, len(replacement)) + replacement)
            else:
                parts.append(data[start:end])
        else:
            end = start + 1 + widths[tag]
            parts.append(data[start:end])
        index += 2 if tag in (5, 6) else 1  # long and double occupy two pool slots
        start = end
    parts.append(data[start:])
    artifact.write_bytes(b"".join(parts))


def compile_to(program, name, output):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".funny-", dir=output) as temp:
        staging = Path(temp)
        jar = staging / "funny-runtime.jar"
        shutil.copyfile(RUNTIME_JAR, jar)
        source = staging / f"{name}.java"
        source.write_text(java_source(program, name), encoding="utf-8")
        javac(["-cp", jar, "-d", staging, source])
        artifact = staging / f"{name}.class"
        restore_method_names(artifact, program.functions)
        for path in (jar, source, artifact):
            path.replace(output / path.name)
    return output / f"{name}.class"
