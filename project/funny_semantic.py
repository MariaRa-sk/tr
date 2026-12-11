"""Names, types, read-only parameters and definite assignment."""

from funny_types import BOOL, INT, Type

from funny_syntax import Diagnostic, INT_ARRAY


class TupleType(Type):
    def __init__(self, members):
        self.members = tuple(members)

    def __str__(self):
        return "(" + ", ".join(map(str, self.members)) + ")"


def result_type(function):
    if function.predicate is not None:
        return BOOL
    types = tuple(binding.typ for binding in function.results)
    return types[0] if len(types) == 1 else TupleType(types)


def statements_in_order(statements):
    for stmt in statements:
        yield stmt
        yield from statements_in_order(stmt.body)
        yield from statements_in_order(stmt.otherwise)


class Checker:
    def __init__(self, functions):
        self.functions = {}
        for function in functions:
            if function.name in self.functions:
                self.error(function.token, f"duplicate function {function.name!r}")
            if len(function.results) > 1 and any(b.typ != INT for b in function.results):
                self.error(function.token, "multiple results must all have type int")
            self.functions[function.name] = function

    @staticmethod
    def error(token, message):
        raise Diagnostic("semantic", token, message)

    def expect(self, token, actual, expected):
        if actual != expected:
            self.error(token, f"expected {expected}, got {actual}")

    def check(self):
        for function in self.functions.values():
            self.function(function)

    def function(self, function):
        self.current = function
        self.params = {binding.name for binding in function.params}
        self.slots = {}
        for binding in function.params + function.results + function.locals:
            self.declare(binding)

        self.array_locals = self.initial_arrays(function)
        if function.predicate is not None:
            self.condition(function.predicate, self.params, annotation=True)
        else:
            if function.requires is not None:
                self.condition(function.requires, self.params, annotation=True)
            after = self.block(function.body, self.params | self.array_locals)
            if after is not None:
                self.check_named_results(function.token, after)
            for binding in function.locals:
                if self.slots[binding.name] is None and binding.name not in self.array_locals:
                    self.error(binding.token, f"cannot infer type of {binding.name!r}")
                if binding.typ is None:
                    binding.typ = self.slots[binding.name] or INT_ARRAY
            if function.ensures is not None:
                names = self.params | {binding.name for binding in function.results}
                self.condition(function.ensures, names, annotation=True)
        for name in sorted(self.array_locals):
            if self.slots.get(name) is None:
                self.slots[name] = INT_ARRAY
        function.slot_types = self.slots

    def initial_arrays(self, function):
        """Find array locals whose initial value exists before their first assignment."""
        arrays = {name for name, typ in self.slots.items() if typ == INT_ARRAY}
        first = {}
        for stmt in statements_in_order(function.body):
            if stmt.kind not in ("assign", "declare"):
                continue
            for index, target in enumerate(stmt.targets):
                if target.name in self.params:
                    self.error(target.token, f"cannot assign to parameter {target.name!r}")
                if self.slots.get(target.name) is not None or target.name in first:
                    continue
                expr = stmt.exprs[index] if len(stmt.exprs) == len(stmt.targets) else None
                first[target.name] = (target.typ, expr)
        # A first assignment may copy another inferred array.
        changed = True
        while changed:
            changed = False
            for name, (declared, expr) in first.items():
                if name in arrays:
                    continue
                if declared == INT_ARRAY or (declared is None and self.is_array_value(expr, arrays)):
                    arrays.add(name)
                    changed = True
        return arrays - self.params

    def is_array_value(self, expr, arrays):
        if expr is None:
            return False
        if expr.kind in ("array", "update"):
            return True
        if expr.kind == "name":
            return expr.value in arrays
        if expr.kind == "call":
            callee = self.functions.get(expr.value)
            return callee is not None and result_type(callee) == INT_ARRAY
        return False

    def declare(self, binding):
        if binding.name in self.slots:
            self.error(binding.token, f"duplicate declaration {binding.name!r}")
        self.slots[binding.name] = binding.typ

    def check_named_results(self, token, assigned):
        for binding in self.current.results:
            if binding.name not in assigned:
                self.error(token, f"result {binding.name!r} may be unassigned")

    def block(self, statements, assigned):
        for stmt in statements:
            if assigned is None:
                # The remainder is unreachable after a guaranteed return.
                break
            kind = stmt.kind
            if kind in ("assign", "declare"):
                assigned = self.assignment(stmt, assigned)
            elif kind == "if":
                self.condition(stmt.exprs[0], assigned)
                first = self.block(stmt.body, assigned)
                second = self.block(stmt.otherwise, assigned)
                if first is None:
                    assigned = second
                elif second is None:
                    assigned = first
                else:
                    assigned = first & second
            elif kind == "while":
                self.condition(stmt.exprs[0], assigned)
                for invariant in stmt.invariants:
                    self.condition(invariant, assigned, annotation=True)
                if stmt.variant is not None:
                    typ = self.expression(stmt.variant, assigned, True)
                    self.expect(stmt.variant.token, typ, INT)
                self.block(stmt.body, assigned)
            elif kind == "block":
                assigned = self.block(stmt.body, assigned)
            elif kind in ("assert", "assume"):
                self.condition(stmt.exprs[0], assigned, annotation=True)
            elif kind == "return":
                if stmt.exprs:
                    types = self.values(stmt.exprs, len(self.current.results), assigned, stmt.token)
                    expected = [binding.typ for binding in self.current.results]
                    for actual, required in zip(types, expected):
                        self.expect(stmt.token, actual, required)
                else:
                    self.check_named_results(stmt.token, assigned)
                assigned = None
        return assigned

    def values(self, exprs, count, assigned, token):
        types = [self.expression(expr, assigned) for expr in exprs]
        if len(types) == 1 and isinstance(types[0], TupleType):
            types = types[0].members
        elif any(isinstance(typ, TupleType) for typ in types):
            self.error(token, "a tuple call must be the sole expression on the right")
        if len(types) != count:
            self.error(token, f"expected {count} value(s), got {len(types)}")
        return types

    def assignment(self, stmt, assigned):
        names = [target.name for target in stmt.targets]
        if len(set(names)) != len(names):
            self.error(stmt.token, "duplicate assignment target")
        types = self.values(stmt.exprs, len(names), assigned, stmt.token)
        for target, typ in zip(stmt.targets, types):
            if target.typ is not None:
                self.expect(target.token, typ, target.typ)
            if stmt.kind == "declare":
                target.typ = typ
                self.declare(target)
            elif self.slots.get(target.name) is None:
                target.typ = typ
                self.slots[target.name] = typ
            else:
                self.expect(target.token, typ, self.slots[target.name])
                target.typ = self.slots[target.name]
        return assigned | set(names)

    def condition(self, expr, assigned, annotation=False):
        self.expect(expr.token, self.expression(expr, assigned, annotation), BOOL)

    def expression(self, expr, assigned, annotation=False, bound=None):
        bound = {} if bound is None else bound
        expr.typ = self.infer(expr, assigned, annotation, bound)
        return expr.typ

    def infer(self, expr, assigned, annotation, bound):
        token, kind, value = expr.token, expr.kind, expr.value
        if kind == "int":
            return INT
        if kind == "bool":
            return BOOL
        if kind == "name":
            if value in bound:
                return bound[value]
            typ = self.slots.get(value)
            if typ is None and value in self.array_locals:
                typ = INT_ARRAY
            if value not in self.slots and typ is None:
                self.error(token, f"unknown variable {value!r}")
            if value not in assigned:
                self.error(token, f"variable {value!r} may be unassigned")
            return typ
        if kind == "quantifier":
            if not annotation:
                self.error(token, "quantifiers are only allowed in specifications")
            names = [binding.name for binding in value]
            if len(set(names)) != len(names) or set(names) & (assigned | set(bound)):
                self.error(token, "duplicate quantified name")
            scope = bound | {binding.name: binding.typ for binding in value}
            typ = self.expression(expr.args[0], assigned, True, scope)
            self.expect(token, typ, BOOL)
            return BOOL

        types = [self.expression(item, assigned, annotation, bound) for item in expr.args]
        if kind == "array":
            for item, typ in zip(expr.args, types):
                self.expect(item.token, typ, INT)
            return INT_ARRAY
        if kind in ("index", "update"):
            self.expect(expr.args[0].token, types[0], INT_ARRAY)
            self.expect(expr.args[1].token, types[1], INT)
            if kind == "update":
                self.expect(expr.args[2].token, types[2], INT)
                return INT_ARRAY
            return INT
        if kind == "unary":
            expected = BOOL if value == "not" else INT
            self.expect(token, types[0], expected)
            return expected
        if kind == "binary":
            if value in ("==", "!="):
                if types[0] not in (INT, BOOL, INT_ARRAY):
                    self.error(token, "equality requires scalar or array operands")
                self.expect(token, types[1], types[0])
                return BOOL
            expected = BOOL if value in ("and", "or", "->") else INT
            for typ in types:
                self.expect(token, typ, expected)
            return INT if value in ("+", "-", "*", "/") else BOOL
        if kind == "call":
            if value == "length":
                if len(types) != 1:
                    self.error(token, "length expects one argument")
                self.expect(token, types[0], INT_ARRAY)
                return INT
            function = self.functions.get(value)
            if function is None:
                self.error(token, f"unknown function {value!r}")
            if function.predicate is not None and not annotation:
                self.error(token, f"formula {value!r} is only allowed in specifications")
            if len(types) != len(function.params):
                self.error(token, f"{value} expects {len(function.params)} argument(s), got {len(types)}")
            for item, actual, binding in zip(expr.args, types, function.params):
                self.expect(item.token, actual, binding.typ)
            return result_type(function)
        raise AssertionError(f"unknown expression {kind}")
