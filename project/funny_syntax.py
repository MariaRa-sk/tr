"""Tokens, AST and parser for the course project syntax."""

from dataclasses import dataclass, field
from functools import lru_cache
import re

from funny_lexer import EPS, Literal, build_funny, nfa_to_dfa, thompson
from lexer import Lexer

from funny_types import ArrayType, BOOL, INT, Type


INT_ARRAY = ArrayType(INT)
TYPE_NAMES = {"int": INT, "bool": BOOL}
PRECEDENCE = {
    "->": 1, "or": 2, "and": 3, "==": 4, "!=": 4, "<": 4, ">": 4, "<=": 4, ">=": 4,
    "+": 5, "-": 5, "*": 6, "/": 6,
}
COMMENTS_OR_STRINGS = re.compile(r'//[^\n]*|"[^"\n]*"')
NON_ASCII = re.compile(r"[^\x00-\x7f]")


class Diagnostic(Exception):
    def __init__(self, stage, token, message):
        super().__init__(f"{token.line}:{token.col}: {stage}: {message}")


@lru_cache(maxsize=1)
def project_dfa():
    nfa, start, _ = build_funny()
    additions = {"=>": "ARROW", "->": "IMPLIES", "→": "IMPLIES", "|": "BAR",
                 "forall": "FORALL", "exists": "EXISTS", "variant": "VARIANT"}
    for priority, (word, kind) in enumerate(additions.items(), start=1):
        first, last = thompson(nfa, Literal(word))
        nfa.add_edge(start, EPS, first)
        nfa.accept[last] = (kind, -priority, False)
    trans, accept, start, _, _ = nfa_to_dfa(nfa, start)
    return trans, accept, start


def tokenize(source):
    def mask_comment(match):
        comment_or_string = match.group()
        if comment_or_string.startswith("//"):
            return NON_ASCII.sub(" ", comment_or_string)
        return comment_or_string

    scanner = Lexer(COMMENTS_OR_STRINGS.sub(mask_comment, source))
    scanner.trans, scanner.accept, scanner.start = project_dfa()
    scanner.trap = None
    tokens = []
    while True:
        token = scanner.next_token()
        tokens.append(token)
        if token.kind == "EOF":
            break
    if scanner.errors:
        error = scanner.errors[0]
        raise Diagnostic("lexer", error, error.msg)
    return tokens


@dataclass
class Expr:
    token: object
    kind: str
    value: object = None
    args: tuple = ()
    typ: Type | None = None


@dataclass
class Binding:
    token: object
    typ: Type | None

    @property
    def name(self):
        return self.token.lexeme


@dataclass
class Stmt:
    token: object
    kind: str
    exprs: tuple = ()
    targets: tuple = ()
    body: tuple = ()
    otherwise: tuple = ()
    invariants: tuple = ()
    variant: Expr | None = None


@dataclass
class Function:
    token: object
    params: tuple
    results: tuple
    locals: tuple = ()
    body: tuple = ()
    requires: Expr | None = None
    ensures: Expr | None = None
    predicate: Expr | None = None
    slot_types: dict = field(default_factory=dict)

    @property
    def name(self):
        return self.token.lexeme


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.index = 0

    @property
    def token(self):
        return self.tokens[self.index]

    def at(self, *values):
        return self.token.lexeme.lower() in values

    def take(self):
        token = self.token
        if token.kind != "EOF":
            self.index += 1
        return token

    def accept(self, value):
        if self.at(value):
            return self.take()
        return None

    def fail(self, message):
        found = repr(self.token.lexeme) if self.token.kind != "EOF" else "end of file"
        raise Diagnostic("parser", self.token, f"{message}; got {found}")

    def expect(self, value):
        token = self.accept(value)
        if token is None:
            self.fail(f"expected {value!r}")
        return token

    def name(self):
        if self.token.kind != "IDENT":
            self.fail("expected identifier")
        return self.take()

    def type_name(self):
        token = self.token
        if self.accept("array"):
            self.expect("<")
            self.expect("int")
            self.expect(">")
            return INT_ARRAY
        if not self.at("int", "bool"):
            self.fail("expected type int, bool or int[]")
        typ = TYPE_NAMES[self.take().lexeme.lower()]
        if self.accept("["):
            self.expect("]")
            if typ != INT:
                raise Diagnostic("parser", token, "only int[] arrays are supported")
            typ = INT_ARRAY
        return typ

    def separated(self, parse_item):
        items = [parse_item()]
        while self.accept(","):
            items.append(parse_item())
        return tuple(items)

    def bindings(self, require_type=True):
        def binding():
            token = self.name()
            if require_type:
                self.expect(":")
                return Binding(token, self.type_name())
            return Binding(token, self.type_name() if self.accept(":") else None)

        return self.separated(binding)

    def declaration_bindings(self, require_type):
        if self.accept("("):
            bindings = self.bindings(require_type)
            self.expect(")")
            return bindings
        return self.bindings(require_type)

    def program(self):
        functions = []
        if self.token.kind == "EOF":
            self.fail("expected a function")
        while self.token.kind != "EOF":
            functions.append(self.function())
        return tuple(functions)

    def function(self):
        self.accept("function")
        token = self.name()
        self.expect("(")
        params = () if self.at(")") else self.bindings()
        self.expect(")")
        if self.accept("=>"):
            condition = self.expression()
            self.accept(";")
            return Function(token, params, (), predicate=condition)

        clauses = {}
        while self.at("requires", "returns", "ensures", "uses"):
            keyword = self.take()
            name = keyword.lexeme.lower()
            if name in clauses:
                raise Diagnostic("parser", keyword, f"duplicate {name} clause")
            if name in ("returns", "uses"):
                clauses[name] = self.declaration_bindings(require_type=name == "returns")
            else:
                clauses[name] = self.expression()

        if "returns" not in clauses:
            self.fail("expected 'returns' clause")
        return Function(
            token, params, clauses["returns"], clauses.get("uses", ()), self.substatements(),
            requires=clauses.get("requires"), ensures=clauses.get("ensures"),
        )

    def block(self):
        self.expect("{")
        body = []
        while not self.at("}"):
            if self.token.kind == "EOF":
                self.fail("expected '}'")
            body.append(self.statement())
        self.expect("}")
        return tuple(body)

    def substatements(self):
        return self.block() if self.at("{") else (self.statement(),)

    def statement(self):
        token = self.token
        if self.accept("if"):
            condition = self.condition()
            body = self.substatements()
            other = self.substatements() if self.accept("else") else ()
            return Stmt(token, "if", (condition,), body=body, otherwise=other)
        if self.accept("while"):
            condition = self.condition()
            invariants = []
            while self.accept("invariant"):
                invariants.append(self.expression())
            variant = self.expression() if self.accept("variant") else None
            return Stmt(token, "while", (condition,), body=self.substatements(),
                        invariants=tuple(invariants), variant=variant)
        if self.at("assert", "assume"):
            kind = self.take().lexeme.lower()
            expr = self.expression()
            self.expect(";")
            return Stmt(token, kind, (expr,))
        if self.accept("return"):
            exprs = () if self.at(";") else self.separated(self.expression)
            self.expect(";")
            return Stmt(token, "return", exprs)
        if self.at("{"):
            return Stmt(token, "block", body=self.block())

        declare = self.accept("var") is not None
        parenthesized = self.accept("(") is not None
        name = self.name()
        if not declare and not parenthesized and self.accept("["):
            index = self.expression()
            self.expect("]")
            self.expect("=")
            value = self.expression()
            self.expect(";")
            update = Expr(name, "update", args=(Expr(name, "name", name.lexeme), index, value))
            return Stmt(token, "assign", (update,), (Binding(name, None),))

        typ = self.type_name() if declare and self.accept(":") else None
        targets = [Binding(name, typ)]
        while self.accept(","):
            targets.append(Binding(self.name(), None))
        if parenthesized:
            self.expect(")")
        self.expect("=")
        values = self.separated(self.expression)
        self.expect(";")
        return Stmt(token, "declare" if declare else "assign", values, tuple(targets))

    def condition(self):
        self.expect("(")
        expr = self.expression()
        self.expect(")")
        return expr

    def expression(self, minimum=1):
        left = self.prefix()
        while True:
            op = "->" if self.token.kind == "IMPLIES" else self.token.lexeme.lower()
            precedence = PRECEDENCE.get(op, 0)
            if precedence < minimum:
                return left
            token = self.take()
            right = self.expression(precedence if op == "->" else precedence + 1)
            left = Expr(token, "binary", op, (left, right))

    def prefix(self):
        token = self.token
        if self.accept("-"):
            if self.token.kind == "INT" and self.token.lexeme == "2147483648":
                self.take()
                return Expr(token, "int", -2147483648)
            return Expr(token, "unary", "-", (self.expression(7),))
        if self.accept("not"):
            return Expr(token, "unary", "not", (self.expression(4),))
        if self.accept("("):
            expr = self.expression()
            self.expect(")")
            return self.subscripts(expr)
        if self.accept("["):
            args = () if self.at("]") else self.separated(self.expression)
            self.expect("]")
            return self.subscripts(Expr(token, "array", args=args))
        if token.kind == "INT":
            self.take()
            if len(token.lexeme) > 10 or int(token.lexeme) > 2147483647:
                raise Diagnostic("parser", token, "integer literal out of int32 range")
            return Expr(token, "int", int(token.lexeme))
        if self.at("true", "false"):
            return Expr(self.take(), "bool", token.lexeme.lower() == "true")
        if self.at("forall", "exists"):
            self.take()
            self.expect("(")
            variables = self.bindings()
            self.expect("|")
            body = self.expression()
            self.expect(")")
            return Expr(token, "quantifier", variables, (body,))
        if token.kind == "IDENT" or self.at("length"):
            self.take()
            if self.accept("("):
                args = () if self.at(")") else self.separated(self.expression)
                self.expect(")")
                expr = Expr(token, "call", token.lexeme, args)
            else:
                expr = Expr(token, "name", token.lexeme)
            return self.subscripts(expr)
        self.fail("expected expression")

    def subscripts(self, expr):
        while token := self.accept("["):
            index = self.expression()
            self.expect("]")
            expr = Expr(token, "index", args=(expr, index))
        return expr


def ast_data(node):
    """Stable JSON tree with positions and type annotations."""
    if isinstance(node, Binding):
        return {"name": node.name, "position": position(node.token),
                "type": str(node.typ) if node.typ is not None else None}
    if isinstance(node, Expr):
        data = {"node": node.kind, "position": position(node.token)}
        if node.value is not None:
            data["value"] = ast_data(node.value) if node.kind == "quantifier" else node.value
        if node.args:
            data["args"] = ast_data(node.args)
        if node.typ is not None:
            data["type"] = str(node.typ)
        return data
    if isinstance(node, Stmt):
        data = {"node": node.kind, "position": position(node.token)}
        for name in ("targets", "exprs", "body", "otherwise", "invariants", "variant"):
            value = getattr(node, name)
            if value:
                data[name] = ast_data(value)
        return data
    if isinstance(node, Function):
        data = {"name": node.name, "position": position(node.token),
                "params": ast_data(node.params), "returns": ast_data(node.results)}
        for name in ("locals", "slot_types", "requires", "ensures", "predicate", "body"):
            value = getattr(node, name)
            if value:
                data[name] = ast_data(value)
        return data
    if isinstance(node, dict):
        return {key: str(value) for key, value in node.items()}
    return [ast_data(value) for value in node]


def position(token):
    return [token.line, token.col]
