"""Lower typed AST to the TAC and basic-block conventions of HW4."""

import ir
from funny_types import BOOL, INT

from funny_semantic import TupleType, result_type
from funny_syntax import INT_ARRAY


class Lowerer:
    def __init__(self, function):
        self.function = function
        self.body = []
        self.locals = []
        self.temp_count = 0
        self.label_count = 0
        params = {binding.name for binding in function.params}
        results = {binding.name for binding in function.results}
        self.slots = {}
        for name, typ in function.slot_types.items():
            kind = "param" if name in params else "result" if name in results else "var"
            self.locals.append(ir.LocalInfo(name, typ, kind))
            self.slots[name] = ir.Var(name, typ)

    def emit(self, *instructions):
        self.body.extend(instructions)

    def temporary(self, typ, across_blocks=False):
        self.temp_count += 1
        name = f"$t{self.temp_count}"
        kind = "var" if across_blocks else "temp"
        self.locals.append(ir.LocalInfo(name, typ, kind))
        return ir.Var(name, typ) if across_blocks else ir.Temp(name, typ)

    def label(self):
        self.label_count += 1
        return f"L{self.label_count}"

    def lower(self):
        function = self.function
        rtype = result_type(function)
        params = [self.slots[binding.name] for binding in function.params]
        result = self.slots[function.results[0].name] if len(function.results) == 1 else ir.Var("$result", rtype)
        if self.statements(function.body):
            self.emit_return([self.slots[binding.name] for binding in function.results])
        return ir.FunctionIR(function.name, params, result, self.locals, self.body)

    def statements(self, statements):
        for stmt in statements:
            kind = stmt.kind
            if kind in ("assign", "declare"):
                values = self.values(stmt.exprs)
                values = [self.call("$copy_array", INT_ARRAY, [value])
                          if isinstance(value, ir.Var) and value.type == INT_ARRAY else value
                          for value in values]
                if len(values) > 1:
                    # All right-hand values are obtained before the first write.
                    values = [self.snapshot(value) for value in values]
                for target, value in zip(stmt.targets, values):
                    self.emit(ir.Copy(self.slots[target.name], value))
            elif kind == "if":
                if not self.conditional(stmt):
                    return False
            elif kind == "while":
                start, end = self.label(), self.label()
                self.emit(ir.Label(start))
                condition = self.expression(stmt.exprs[0])
                self.emit(ir.Cond(condition, "==", ir.Const(False, BOOL), end))
                if self.statements(stmt.body):
                    self.emit(ir.Goto(start))
                self.emit(ir.Label(end))
            elif kind == "block":
                if not self.statements(stmt.body):
                    return False
            elif kind == "return":
                values = (self.values(stmt.exprs) if stmt.exprs else
                          [self.slots[binding.name] for binding in self.function.results])
                self.emit_return(values)
                return False
            # assert/assume and other specification clauses are checked on AST.
        return True

    def conditional(self, stmt):
        alternative = self.label()
        condition = self.expression(stmt.exprs[0])
        self.emit(ir.Cond(condition, "==", ir.Const(False, BOOL), alternative))
        first = self.statements(stmt.body)
        if not stmt.otherwise:
            self.emit(ir.Label(alternative))
            return True

        end = self.label() if first else None
        if first:
            self.emit(ir.Goto(end))
        self.emit(ir.Label(alternative))
        second = self.statements(stmt.otherwise)
        if first:
            self.emit(ir.Label(end))
        return first or second

    def snapshot(self, value):
        if not isinstance(value, ir.Var):
            return value
        place = self.temporary(value.type)
        self.emit(ir.Copy(place, value))
        return place

    def values(self, exprs):
        values = [self.expression(expr) for expr in exprs]
        if len(values) != 1 or not isinstance(values[0].type, TupleType):
            return values
        packed = values[0]
        unpacked = []
        for index, typ in enumerate(packed.type.members):
            place = self.temporary(typ)
            self.emit(ir.ALoad(place, packed, ir.Const(index, INT)))
            unpacked.append(place)
        return unpacked

    def emit_return(self, values):
        result = values[0] if len(values) == 1 else self.call(
            "$tuple", result_type(self.function), values,
        )
        self.emit(ir.Return(result))

    def call(self, name, typ, args):
        place = self.temporary(typ)
        self.emit(*(ir.Param(arg) for arg in args), ir.Call(place, name, len(args)))
        return place

    def expression(self, expr):
        if expr.kind in ("int", "bool"):
            return ir.Const(expr.value, expr.typ)
        if expr.kind == "name":
            return self.slots[expr.value]
        if expr.kind == "binary" and expr.value in ("and", "or", "->"):
            return self.short_circuit(expr)

        args = [self.expression(arg) for arg in expr.args]
        if expr.kind == "update":
            return self.call("$with", expr.typ, args)
        if expr.kind == "array":
            return self.call("$array", expr.typ, args)
        if expr.kind == "call" and expr.value != "length":
            return self.call(expr.value, expr.typ, args)

        place = self.temporary(expr.typ)
        if expr.kind == "binary":
            self.emit(ir.BinOp(place, expr.value, *args))
        elif expr.kind == "index":
            self.emit(ir.ALoad(place, *args))
        elif expr.kind in ("unary", "call"):
            self.emit(ir.UnOp(place, expr.value, *args))
        else:
            raise AssertionError(f"unknown expression {expr.kind}")
        return place

    def short_circuit(self, expr):
        place = self.temporary(BOOL, across_blocks=True)
        end = self.label()
        left = self.expression(expr.args[0])
        short_value = ir.Const(expr.value != "and", BOOL)
        trigger = ir.Const(expr.value == "or", BOOL)
        self.emit(ir.Copy(place, short_value), ir.Cond(left, "==", trigger, end))
        right = self.expression(expr.args[1])
        self.emit(ir.Copy(place, right), ir.Label(end))
        return place


def lower(functions):
    return ir.ProgramIR([Lowerer(function).lower()
                         for function in functions if function.predicate is None])
