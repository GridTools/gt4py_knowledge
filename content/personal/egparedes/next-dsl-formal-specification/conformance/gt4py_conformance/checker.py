"""Reference checker for kind ``core``.

Decides whether a Python module is a well-formed core module and, if not, which
rule of the specification it breaks. It implements the well-formedness rules
only: the verdict ``undefined`` is a property of an execution and is never
reported here.

The operator table, the rule identifiers and the catalogue of excluded
constructs come from ``core.toml``.
"""

from __future__ import annotations

import ast
import dataclasses
import inspect
import sys
from typing import Any

from . import tables

Type = Any  # "bool" | "int" | "float" | ("tuple", (Type, ...)) | ("class", name)

SCALARS = ("bool", "int", "float")
NUMERIC = ("int", "float")
PUREPY_TYPE_NAMES = {"str", "object", "list", "dict", "tuple", "range", "Callable", "Literal", "Never", "Sized", "None"}
RESERVED = {"bool", "int", "float", "tuple", "dataclass", "print", "str", "object", "list", "dict", "len", "range", "round"}
SOFT_KEYWORDS = {"_", "match", "case", "type"}
PUREPY_MODULES = {"builtins", "sys", "typing", "dataclasses"}

BINOPS = {
    ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%",
    ast.Pow: "**", ast.BitOr: "|", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=",
}  # fmt: skip
UNOPS = {ast.Not: "not", ast.USub: "-", ast.UAdd: "+"}
BITWISE = (ast.BitAnd, ast.BitXor, ast.LShift, ast.RShift, ast.MatMult)
PYTHON_TYPES = {"bool": bool, "int": int, "float": float, "tuple": tuple}


def show(t: Type) -> str:
    if isinstance(t, str):
        return t
    if t[0] == "tuple":
        return "tuple[" + ", ".join(show(c) for c in t[1]) + "]"
    return t[1]


@dataclasses.dataclass(frozen=True)
class Diagnostic:
    verdict: str
    judgement: str
    rule: str | None  # None when the specification names only the judgement
    id: str  # identifier in core.toml
    message: str
    line: int
    col: int

    def __str__(self) -> str:
        where = f"rule {self.rule}" if self.rule else f"judgement {self.judgement}"
        return f"{self.line}:{self.col}: {self.message} [{self.verdict}, {where}]"


@dataclasses.dataclass(frozen=True)
class Result:
    verdict: str
    diagnostic: Diagnostic | None = None

    def __str__(self) -> str:
        return "accept" if self.diagnostic is None else str(self.diagnostic)


class _Reject(Exception):
    def __init__(self, diagnostic: Diagnostic) -> None:
        super().__init__(str(diagnostic))
        self.diagnostic = diagnostic


def _diag(ident: str, node: ast.AST | None, message: str) -> Diagnostic:
    tab = tables.load()
    line, col = getattr(node, "lineno", 0), getattr(node, "col_offset", 0)
    if ident in tab.rules:
        rule = tab.rules[ident]
        return Diagnostic(rule.verdict, rule.judgement, None if rule.unnamed else rule.id, ident, message, line, col)
    entry = tab.syntax[ident]
    judgement = "omitted" if entry["verdict"] == "omitted" else "syntax"
    return Diagnostic(entry["verdict"], judgement, ident, ident, message, line, col)


def _fail(ident: str, node: ast.AST | None, message: str) -> _Reject:
    return _Reject(_diag(ident, node, message))


# ------------------------------------------------------------------ syntax pass


class _Syntax:
    """Collects every construct outside the core grammar, without typing anything."""

    def __init__(self) -> None:
        self.found: list[Diagnostic] = []

    def add(self, ident: str, node: ast.AST, message: str) -> None:
        self.found.append(_diag(ident, node, message))

    # -- module level
    def module(self, tree: ast.Module) -> None:
        for node in ast.walk(tree):
            names = [getattr(node, attribute, None) for attribute in ("id", "arg", "name", "attr")]
            if isinstance(node, (ast.Name, ast.arg, ast.FunctionDef, ast.ClassDef, ast.Attribute)):
                for name in names:
                    if name in SOFT_KEYWORDS:
                        self.add("name-keyword", node, f"'{name}' is not allowed as an identifier")
        seen_other = False
        for item in tree.body:
            if isinstance(item, (ast.Import, ast.ImportFrom)):
                if seen_other:
                    self.add("import-position", item, "import after another statement")
                self.import_(item)
                continue
            seen_other = True
            if isinstance(item, ast.ClassDef):
                self.class_(item)
            elif isinstance(item, ast.FunctionDef):
                self.function(item)
            elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.value is not None:
                self.annotation(item.annotation)
                self.expr(item.value)
            elif _is_print(item):
                self.print_(item.value)  # type: ignore[attr-defined]
            elif isinstance(item, ast.Assign) and len(item.targets) == 1 and isinstance(item.targets[0], ast.Name):
                self.expr(item.value)  # in the grammar of PurePy; ill-formed by rule `assign`
            elif not self.statement_kind(item):
                self.add("module-item", item, "statement not allowed at module level")

    def import_(self, item: ast.Import | ast.ImportFrom) -> None:
        ok = (
            isinstance(item, ast.ImportFrom)
            and item.module == "dataclasses"
            and item.level == 0
            and [(a.name, a.asname) for a in item.names] == [("dataclass", None)]
        )
        if ok:
            return
        if isinstance(item, ast.ImportFrom):
            modules = [item.module or ""]
        else:
            modules = [alias.name for alias in item.names]
        roots = {module.split(".")[0] for module in modules}
        if any(alias.name == "*" for alias in item.names):
            self.add("import-star", item, "from M import *")
        elif getattr(item, "level", 0) > 0:
            self.add("import-library", item, "relative import")
        elif roots <= PUREPY_MODULES:
            self.add("import", item, f"import from '{modules[0]}' is outside the core")
        elif roots & (sys.stdlib_module_names - PUREPY_MODULES):
            self.add("import-library", item, f"module '{modules[0]}' is omitted from this version")
        # a module of the program itself is left to the typing pass: rule core-single-module

    def class_(self, item: ast.ClassDef) -> None:
        decorators = item.decorator_list
        if not (len(decorators) == 1 and isinstance(decorators[0], ast.Name) and decorators[0].id == "dataclass"):
            self.add("class-form", item, "class without a plain @dataclass decorator")
        if getattr(item, "type_params", None):
            self.add("generic", item, "type parameters")
        if item.bases:
            self.add("class-extend", item, "dataclass inheritance")
        if item.keywords:
            self.add("class-form", item, "class keyword arguments")
        if all(isinstance(member, ast.Pass) for member in item.body):
            self.add("class-empty", item, "dataclass without fields")
            return
        for member in item.body:
            if isinstance(member, ast.AnnAssign) and isinstance(member.target, ast.Name) and member.value is None:
                self.annotation(member.annotation)
            else:
                self.add("class-form", member, "dataclass member other than a field declaration")

    def function(self, item: ast.FunctionDef) -> None:
        if item.decorator_list:
            self.add("decorator", item, "decorator on a function")
        if getattr(item, "type_params", None):
            self.add("generic", item, "type parameters")
        args = item.args
        if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg:
            self.add("param-kind", item, "parameter kind omitted from this version")
        if args.defaults or args.kw_defaults:
            self.add("default-arg", item, "default parameter value")
        for arg in args.args:
            if arg.annotation is None:
                self.add("def-unannotated", arg, f"parameter '{arg.arg}' has no annotation")
            else:
                self.annotation(arg.annotation)
        if item.returns is None:
            self.add("def-unannotated", item, f"'{item.name}' has no return annotation")
        else:
            self.annotation(item.returns)
        self.block(item.body, docstring=True)

    def print_(self, call: ast.Call) -> None:
        if len(call.args) != 1 or call.keywords or isinstance(call.args[0], ast.Starred):
            self.add("print", call, "print takes exactly one positional argument")
        for arg in call.args:
            self.expr(arg)

    # -- statements
    def statement_kind(self, s: ast.stmt) -> bool:
        """Report a statement that is outside the grammar wherever it occurs."""
        kinds: list[tuple[tuple[type, ...], str, str]] = [
            ((ast.While,), "stmt-while", "while loop"),
            ((ast.For, ast.AsyncFor), "stmt-for", "for loop"),
            ((ast.AugAssign,), "stmt-augassign", "augmented assignment"),
            ((ast.Global, ast.Nonlocal), "stmt-global", "global or nonlocal"),
            ((ast.Delete,), "stmt-del", "del"),
            ((ast.Match,), "match", "match statement"),
            ((ast.Assert,), "assert", "assert statement"),
            ((ast.Try, ast.Raise, ast.With, ast.AsyncWith, ast.AsyncFunctionDef), "exceptions-effects", "exceptions and effects"),
        ]
        if hasattr(ast, "TryStar"):
            kinds.append(((ast.TryStar,), "exceptions-effects", "exceptions and effects"))
        for classes, ident, message in kinds:
            if isinstance(s, classes):
                self.add(ident, s, message)
                return True
        return False

    def block(self, body: list[ast.stmt], docstring: bool = False) -> None:
        for index, s in enumerate(body):
            if isinstance(s, ast.Return):
                if s.value is not None:
                    self.expr(s.value)
            elif isinstance(s, ast.AnnAssign):
                if not isinstance(s.target, ast.Name):
                    self.add("stmt-mutation", s, "assignment to an attribute or subscript")
                self.annotation(s.annotation)
                if s.value is not None:
                    self.expr(s.value)
            elif isinstance(s, ast.Assign):
                target = s.targets[0]
                if len(s.targets) > 1:
                    self.add("chained-assignment", s, "chained assignment")
                elif isinstance(target, (ast.Tuple, ast.List, ast.Starred)):
                    self.add("unpacking-assignment", s, "unpacking assignment")
                elif not isinstance(target, ast.Name):
                    self.add("stmt-mutation", s, "assignment to an attribute or subscript")
                self.expr(s.value)
            elif isinstance(s, ast.If):
                self.expr(s.test)
                self.block(s.body)
                self.block(s.orelse)
            elif isinstance(s, ast.Pass):
                pass
            elif isinstance(s, ast.Expr):
                is_doc = isinstance(s.value, ast.Constant) and isinstance(s.value.value, str)
                if is_doc and docstring and index == 0:
                    continue
                if _is_print(s):
                    self.add("print", s, "print inside a function")
                else:
                    self.add("stmt-expr", s, "expression statement")
                    self.expr(s.value)
            elif isinstance(s, ast.FunctionDef):
                self.add("stmt-nested-def", s, "nested function definition")
            elif isinstance(s, ast.ClassDef):
                self.add("class-form", s, "class definition inside a function")
            elif isinstance(s, (ast.Import, ast.ImportFrom)):
                self.add("import-position", s, "import inside a function")
            elif not self.statement_kind(s):
                self.add("module-item", s, "statement outside the core grammar")

    # -- expressions
    def expr(self, e: ast.expr) -> None:
        for node in ast.walk(e):
            if isinstance(node, ast.Constant):
                value = node.value
                if isinstance(value, str):
                    self.add("expr-str", node, "string literal")
                elif value is None:
                    self.add("expr-none", node, "None")
                elif not isinstance(value, (bool, int, float)):
                    self.add("literal-kind", node, "complex, bytes or ellipsis literal")
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
                self.add("bitwise-operator", node, "operator '~'")
            elif isinstance(node, ast.BinOp) and isinstance(node.op, BITWISE):
                self.add("bitwise-operator", node, "bitwise operator")
            elif isinstance(node, ast.Compare):
                if len(node.ops) > 1:
                    self.add("chained-comparison", node, "chained comparison")
                elif isinstance(node.ops[0], (ast.Is, ast.IsNot)):
                    self.add("expr-is", node, "identity operator")
                elif isinstance(node.ops[0], (ast.In, ast.NotIn)):
                    self.add("expr-in", node, "membership operator")
            elif isinstance(node, ast.Tuple) and not node.elts:
                self.add("expr-empty-tuple", node, "empty tuple")
            elif isinstance(node, ast.Slice):
                self.add("slicing", node, "slice")
            elif isinstance(node, ast.Starred):
                self.add("starred", node, "starred expression")
            elif isinstance(node, ast.keyword) and node.arg is None:
                self.add("starred", node.value, "dictionary unpacking in a call")
            elif isinstance(node, ast.Lambda):
                self.add("expr-lambda", node, "lambda")
            elif isinstance(node, (ast.ListComp, ast.DictComp, ast.GeneratorExp)):
                self.add("expr-comprehension", node, "comprehension")
            elif isinstance(node, ast.SetComp) or isinstance(node, ast.Set):
                self.add("set", node, "set")
            elif isinstance(node, ast.List):
                self.add("expr-list", node, "list display")
            elif isinstance(node, ast.Dict):
                self.add("expr-dict", node, "dictionary display")
            elif isinstance(node, ast.JoinedStr):
                self.add("fstring", node, "f-string")
            elif isinstance(node, ast.NamedExpr):
                self.add("expr-walrus", node, "assignment expression")
            elif isinstance(node, (ast.Yield, ast.YieldFrom)):
                self.add("expr-yield", node, "yield")
            elif isinstance(node, ast.Await):
                self.add("exceptions-effects", node, "await")

    def annotation(self, a: ast.expr) -> None:
        for node in ast.walk(a):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.add("type-form", node, "string annotation")
            elif isinstance(node, ast.Constant) and node.value is Ellipsis:
                self.add("type-form", node, "variadic tuple type")


def _is_print(s: ast.stmt) -> bool:
    return (
        isinstance(s, ast.Expr)
        and isinstance(s.value, ast.Call)
        and isinstance(s.value.func, ast.Name)
        and s.value.func.id == "print"
    )


def _int_literal(e: ast.expr) -> int | None:
    """The value of an integer literal, with an optional sign; None for anything else."""
    if isinstance(e, ast.Constant) and type(e.value) is int:
        return e.value
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, (ast.USub, ast.UAdd)):
        inner = e.operand
        if isinstance(inner, ast.Constant) and type(inner.value) is int:
            return -inner.value if isinstance(e.op, ast.USub) else inner.value
    return None


# ------------------------------------------------------------------ typing pass


@dataclasses.dataclass
class _Var:
    type: Type
    # "later": declared further down; the name is already local, as in Python
    # "unassigned" | "assigned" | "maybe": declared, with what is known of its value
    # "out": declared in a branch that has ended
    state: str


class _Typing:
    def __init__(self, tree: ast.Module) -> None:
        self.tab = tables.load()
        self.classes: dict[str, list[tuple[str, Type]]] = {}
        self.functions: dict[str, tuple[list[Type], Type]] = {}
        self.constants: dict[str, Type] = {}
        self.all_functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.all_classes = {n.name for n in tree.body if isinstance(n, ast.ClassDef)}
        self.all_constants = {
            n.target.id for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
        }
        self.in_function = False

    # -- module
    def module(self, tree: ast.Module) -> None:
        bound: set[str] = set()
        imported = False
        for item in tree.body:
            name = item.target.id if isinstance(item, ast.AnnAssign) else getattr(item, "name", None)  # type: ignore[union-attr]
            if name is not None:
                if name in RESERVED:
                    raise _fail("core-reserved-name", item, f"'{name}' is a predefined name")
                if name in bound:
                    raise _fail("module", item, f"'{name}' is already bound at module level")
                bound.add(name)
            if isinstance(item, (ast.Import, ast.ImportFrom)):
                if getattr(item, "module", None) != "dataclasses":
                    raise _fail("core-single-module", item, "a core program is one module")
                if imported:
                    raise _fail("module", item, "'dataclass' is imported twice")
                imported = True
            elif isinstance(item, ast.Assign):
                raise _fail("assign", item, f"'{item.targets[0].id}' is assigned but never declared")  # type: ignore[attr-defined]
            elif isinstance(item, ast.ClassDef):
                if not imported:
                    raise _fail("class", item, "'dataclass' is not imported")
                names = [m.target.id for m in item.body]  # type: ignore[attr-defined]
                for field in names:
                    if names.count(field) > 1:
                        raise _fail("class", item, f"duplicate field '{field}' in class '{item.name}'")
                fields = [(m.target.id, self.resolve(m.annotation)) for m in item.body]  # type: ignore[attr-defined]
                self.classes[item.name] = fields
            elif isinstance(item, ast.AnnAssign):
                declared = self.resolve(item.annotation)
                self.check(item.value, declared, "declare-assign", {})  # type: ignore[arg-type]
                self.constants[item.target.id] = declared  # type: ignore[attr-defined]
            elif isinstance(item, ast.FunctionDef):
                self.function(item)
            elif _is_print(item):
                self.synth(item.value.args[0], {})  # type: ignore[attr-defined]

    def function(self, item: ast.FunctionDef) -> None:
        params = [(a.arg, self.resolve(a.annotation)) for a in item.args.args]  # type: ignore[arg-type]
        returns = self.resolve(item.returns)  # type: ignore[arg-type]
        env = {name: _Var(t, "assigned") for name, t in params}
        seen = {name for name, _ in params}
        for arg in item.args.args:
            if arg.arg in RESERVED:
                raise _fail("core-reserved-name", arg, f"'{arg.arg}' is a predefined name")
        for node in ast.walk(item):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.target.id in RESERVED:
                    raise _fail("core-reserved-name", node, f"'{node.target.id}' is a predefined name")
                if node.target.id in seen:
                    raise _fail("def-body", node, f"'{node.target.id}' is already declared")
                seen.add(node.target.id)
                env[node.target.id] = _Var(None, "later")
        self.in_function = True
        if not self.block(item.body, env, returns):
            raise _fail("def-body", item, f"'{item.name}' does not return on every path")
        self.in_function = False
        self.functions[item.name] = ([t for _, t in params], returns)

    # -- types
    def resolve(self, a: ast.expr) -> Type:
        if isinstance(a, ast.Name):
            if a.id in SCALARS:
                return a.id
            if a.id in self.classes:
                return ("class", a.id)
            if a.id in self.all_classes:
                raise _fail("resolve-type", a, f"class '{a.id}' is unbound at this point")
            if a.id in PUREPY_TYPE_NAMES:
                raise _fail("core-type", a, f"'{a.id}' is not a core type")
            raise _fail("resolve-type", a, f"'{a.id}' is not a type")
        if isinstance(a, ast.Constant) and a.value is None:
            raise _fail("core-type", a, "'None' is not a core type")
        if isinstance(a, ast.Subscript) and isinstance(a.value, ast.Name):
            if a.value.id == "tuple":
                parts = a.slice.elts if isinstance(a.slice, ast.Tuple) else [a.slice]
                if not parts:
                    raise _fail("core-type", a, "the empty tuple type is not a core type")
                return ("tuple", tuple(self.resolve(p) for p in parts))
            if a.value.id in PUREPY_TYPE_NAMES:
                raise _fail("core-type", a, f"'{a.value.id}[...]' is not a core type")
        if isinstance(a, ast.BinOp) and isinstance(a.op, ast.BitOr):
            raise _fail("core-type", a, "union types are not core types")
        raise _fail("resolve-type", a, "not a type")

    # -- statements; returns True when the block returns on every path
    def block(self, body: list[ast.stmt], env: dict[str, _Var], returns: Type) -> bool:
        returned = False
        for s in body:
            if returned:
                raise _fail("seq", s, "unreachable statement")
            if isinstance(s, ast.AnnAssign):
                name = s.target.id  # type: ignore[attr-defined]
                declared = self.resolve(s.annotation)
                if s.value is not None:
                    self.check(s.value, declared, "declare-assign", env)
                env[name] = _Var(declared, "assigned" if s.value is not None else "unassigned")
            elif isinstance(s, ast.Assign):
                name = s.targets[0].id  # type: ignore[attr-defined]
                var = env.get(name)
                if var is None:
                    raise _fail("assign", s, f"'{name}' is assigned but never declared")
                if var.state != "unassigned":
                    raise _fail("assign", s, f"'{name}' may already be assigned, or is not declared at this point")
                self.check(s.value, var.type, "assign", env)
                var.state = "assigned"
            elif isinstance(s, ast.Return):
                if s.value is None:
                    raise _fail("return-none", s, "bare return")
                self.check(s.value, returns, "return", env)
                returned = True
            elif isinstance(s, ast.If):
                returned = self.if_(s, env, returns)
        return returned

    def if_(self, s: ast.If, env: dict[str, _Var], returns: Type) -> bool:
        self.check(s.test, "bool", "if-else" if s.orelse else "if", env)
        branches = []
        for body in (s.body, s.orelse):
            branch_env = {name: dataclasses.replace(var) for name, var in env.items()}
            branches.append((self.block(body, branch_env, returns), branch_env))
        live = [branch_env for branch_returns, branch_env in branches if not branch_returns]
        for _, branch_env in branches:
            for name, var in branch_env.items():
                if env[name].state == "later" and var.state != "later":
                    env[name] = _Var(var.type, "out")
        for name, var in env.items():
            if var.state == "out" or not live:
                continue
            states = {branch_env[name].state for branch_env in live}
            var.state = states.pop() if len(states) == 1 else "maybe"
        return not live

    # -- expressions
    def check(self, e: ast.expr, expected: Type, rule: str, env: dict[str, _Var]) -> None:
        if isinstance(e, ast.IfExp):
            self.check(e.test, "bool", "cond", env)
            self.check(e.body, expected, "cond", env)
            self.check(e.orelse, expected, "cond", env)
            return
        if isinstance(e, ast.Tuple) and isinstance(expected, tuple) and expected[0] == "tuple":
            if len(e.elts) == len(expected[1]):
                for part, part_type in zip(e.elts, expected[1]):
                    self.check(part, part_type, "tuple", env)
                return
        given = self.synth(e, env)
        if given == expected:
            return
        if _promotes(given, expected):
            raise _fail("core-no-promotion", e, f"expected type {show(expected)}, given {show(given)}; the core has no implicit int-to-float conversion")
        raise _fail(rule, e, f"expected type {show(expected)}, given {show(given)}")

    def synth(self, e: ast.expr, env: dict[str, _Var]) -> Type:
        literal = _int_literal(e)
        if literal is not None:
            bits = self.tab.meta["int_bits"]
            if not -(2 ** (bits - 1)) <= literal < 2 ** (bits - 1):
                raise _fail("core-literal", e, f"integer literal {literal} is outside the int{bits} range")
            return "int"
        if isinstance(e, ast.Constant):
            return "bool" if isinstance(e.value, bool) else "float"
        if isinstance(e, ast.Name):
            return self.name(e, env)
        if isinstance(e, ast.UnaryOp):
            op = UNOPS[type(e.op)]
            operand = self.synth(e.operand, env)
            entry = self.tab.unops.get((op, operand))
            if entry is None:
                raise _fail("unop", e, f"no overload of '{op}' at operand type {show(operand)}")
            return entry[0]
        if isinstance(e, ast.BinOp):
            return self.binop(e, BINOPS[type(e.op)], e.left, e.right, env)
        if isinstance(e, ast.Compare):
            return self.binop(e, BINOPS[type(e.ops[0])], e.left, e.comparators[0], env)
        if isinstance(e, ast.BoolOp):
            rule = "and" if isinstance(e.op, ast.And) else "or"
            for value in e.values:
                self.check(value, "bool", rule, env)
            return "bool"
        if isinstance(e, ast.IfExp):
            self.check(e.test, "bool", "cond", env)
            left, right = self.synth(e.body, env), self.synth(e.orelse, env)
            if left == right:
                return left
            if _promotes(left, right) or _promotes(right, left):
                raise _fail("core-no-promotion", e, f"branches have types {show(left)} and {show(right)}")
            raise _fail("cond", e.orelse, f"expected type {show(left)}, given {show(right)}")
        if isinstance(e, ast.Tuple):
            return ("tuple", tuple(self.synth(part, env) for part in e.elts))
        if isinstance(e, ast.Subscript):
            return self.subscript(e, env)
        if isinstance(e, ast.Attribute):
            owner = self.synth(e.value, env)
            if isinstance(owner, tuple) and owner[0] == "class":
                for field, field_type in self.classes[owner[1]]:
                    if field == e.attr:
                        return field_type
                raise _fail("attr-object", e, f"class '{owner[1]}' has no field '{e.attr}'")
            python_type = PYTHON_TYPES[owner if isinstance(owner, str) else "tuple"]
            if hasattr(python_type, e.attr):
                raise _fail("attribute-builtin", e, f"'{python_type.__name__}.{e.attr}' is omitted from this version")
            raise _fail("synth-other", e, f"values of type {show(owner)} have no attributes")
        if isinstance(e, ast.Call):
            return self.call(e, env)
        raise _fail("module-item", e, "expression outside the core grammar")

    def name(self, e: ast.Name, env: dict[str, _Var]) -> Type:
        var = env.get(e.id)
        if var is not None:
            if var.state == "assigned":
                return var.type
            reason = {
                "later": "is unbound: it is declared later in this function",
                "unassigned": "is declared but not yet assigned",
                "maybe": "is not definitely assigned",
                "out": "is not definitely assigned: declared in a branch",
            }[var.state]
            raise _fail("var", e, f"'{e.id}' {reason}")
        if e.id in self.constants:
            return self.constants[e.id]
        if e.id in self.all_functions or e.id in self.all_classes:
            raise _fail("core-first-order", e, f"'{e.id}' is not a value")
        if e.id in self.all_constants:
            raise _fail("var", e, f"'{e.id}' is unbound at this point")
        raise _fail("var", e, f"'{e.id}' is not defined")

    def binop(self, e: ast.expr, op: str, left: ast.expr, right: ast.expr, env: dict[str, _Var]) -> Type:
        lt, rt = self.synth(left, env), self.synth(right, env)
        if op == "**":
            return self.power(e, lt, rt, right)
        if op == "|":
            raise _fail("binop", e, f"no overload of '|' at operand types {show(lt)} and {show(rt)}")
        llit, rlit = _int_literal(left), _int_literal(right)
        limit = self.tab.meta["float_exact_int"]
        if llit is not None and rt == "float":
            if abs(llit) > limit:
                raise _fail("core-literal", left, f"integer literal {llit} is not exactly representable as a float")
            lt = "float"
        elif rlit is not None and lt == "float":
            if abs(rlit) > limit:
                raise _fail("core-literal", right, f"integer literal {rlit} is not exactly representable as a float")
            rt = "float"
        entry = self.tab.binops.get((op, lt, rt))
        if entry is not None:
            return entry[0]
        where = f"no overload of '{op}' at operand types {show(lt)} and {show(rt)}"
        if lt in NUMERIC and rt in NUMERIC and lt != rt:
            raise _fail("core-no-promotion", e, where + "; the core does not mix int and float")
        if op in ("==", "!=") and lt == rt == "bool":
            raise _fail("bool-equality", e, where)
        if op == "%" and lt == rt == "float":
            raise _fail("float-modulo", e, where)
        equality_or_concat = op in ("==", "!=", "+")
        if equality_or_concat and not isinstance(lt, str) and not isinstance(rt, str) and lt[0] == rt[0]:
            raise _fail("core-scalar-operands", e, where)
        raise _fail("binop", e, where)

    def power(self, e: ast.expr, base: Type, exponent: Type, exponent_node: ast.expr) -> Type:
        literal = _int_literal(exponent_node)
        if base == "float" and literal is not None:
            return "float"
        if base == "int" and literal is not None and literal >= 0:
            return "int"
        if base in NUMERIC and exponent == "int":
            raise _fail("core-pow", e, "the exponent must be an integer literal, non-negative for an int base")
        raise _fail("binop", e, f"no overload of '**' at operand types {show(base)} and {show(exponent)}")

    def subscript(self, e: ast.Subscript, env: dict[str, _Var]) -> Type:
        owner = self.synth(e.value, env)
        if not (isinstance(owner, tuple) and owner[0] == "tuple"):
            raise _fail("synth-other", e, f"values of type {show(owner)} cannot be subscripted")
        index = _int_literal(e.slice)
        if index is None:
            given = self.synth(e.slice, env)
            if given == "int":
                raise _fail("core-index-literal", e.slice, "a tuple index must be an integer literal")
            raise _fail("synth-other", e.slice, f"a tuple index has type int, given {show(given)}")
        size = len(owner[1])
        if not -size <= index < size:
            rule = "subscript-tuple" if index >= 0 else "subscript-tuple-neg"
            raise _fail(rule, e.slice, f"index {index} out of range for tuple of length {size}")
        return owner[1][index]

    def call(self, e: ast.Call, env: dict[str, _Var]) -> Type:
        if not isinstance(e.func, ast.Name):
            raise _fail("core-first-order", e.func, "a callee must be the name of a function or dataclass")
        name = e.func.id
        if name in env:
            if env[name].state == "later":
                raise _fail("var", e, f"'{name}' is unbound: it is declared later in this function")
            raise _fail("call", e, f"'{name}' is a variable, not a function")
        if name in self.functions:
            params, returns = self.functions[name]
            if e.keywords:
                raise _fail("call", e, "keyword arguments in a call other than a constructor call")
            if len(e.args) != len(params):
                raise _fail("call", e, f"call expects {len(params)} arguments, given {len(e.args)}")
            for arg, param in zip(e.args, params):
                self.check(arg, param, "call", env)
            return returns
        if name in self.classes:
            return self.construct(e, name, env)
        if name in self.all_classes:
            raise _fail("var", e, f"class '{name}' is unbound at this point")
        if name in self.all_functions:
            raise _fail("core-order", e, f"'{name}' is called before its definition, or recursively")
        if name == "print":
            raise _fail("print", e, "print as an expression")
        if name == "round":
            raise _fail("round", e, "'round' is omitted from this version")
        if name in ("len", "range"):
            raise _fail("core-builtin", e, f"'{name}' is not available in the core")
        if name in self.constants or name in SCALARS:
            raise _fail("var", e, f"'{name}' is not callable")
        raise _fail("var", e, f"'{name}' is not defined")

    def construct(self, e: ast.Call, name: str, env: dict[str, _Var]) -> Type:
        fields = self.classes[name]
        if len(e.args) + len(e.keywords) != len(fields):
            raise _fail("constr", e, f"constructor for '{name}' expects {len(fields)} arguments, got {len(e.args) + len(e.keywords)}")
        remaining = dict(fields[len(e.args) :])
        for arg, (_, field_type) in zip(e.args, fields):
            self.check(arg, field_type, "constr", env)
        for keyword in e.keywords:
            if keyword.arg not in remaining:
                raise _fail("constr", e, f"constructor keywords for '{name}' must be {', '.join(remaining) or 'absent'}")
            self.check(keyword.value, remaining.pop(keyword.arg), "constr", env)
        return ("class", name)


def _promotes(given: Type, expected: Type) -> bool:
    """True when `given` differs from `expected` only by int where float is expected."""
    if given == "int" and expected == "float":
        return True
    if isinstance(given, tuple) and isinstance(expected, tuple) and given[0] == expected[0] == "tuple":
        if len(given[1]) == len(expected[1]):
            pairs = list(zip(given[1], expected[1]))
            return all(g == x or _promotes(g, x) for g, x in pairs) and any(g != x for g, x in pairs)
    return False


# ------------------------------------------------------------------- interface


def check_source(source: str) -> Result:
    """Check a whole module against the rules for kind ``core``."""
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return _result(_python_syntax(error))
    syntax = _Syntax()
    syntax.module(tree)
    for verdict in ("reject-syntax", "omitted"):
        for diagnostic in syntax.found:
            if diagnostic.verdict == verdict:
                return _result(diagnostic)
    try:  # errors the Python compiler reports after parsing, such as a duplicate parameter
        compile(source, "<core>", "exec", dont_inherit=True)
    except SyntaxError as error:
        return _result(_python_syntax(error))
    try:
        _Typing(tree).module(tree)
    except _Reject as reject:
        return _result(reject.diagnostic)
    return Result("accept")


def _python_syntax(error: SyntaxError) -> Diagnostic:
    return Diagnostic("reject-syntax", "syntax", "python-syntax", "python-syntax", error.msg, error.lineno or 0, error.offset or 0)


def _result(diagnostic: Diagnostic) -> Result:
    return Result(diagnostic.verdict, diagnostic)


def check_function(function: Any) -> Result:
    """Check a live function object: is it a valid ``core`` definition?

    The module that defines the function is read from its source file; see
    :func:`check_definition`.
    """
    module = sys.modules[function.__module__]
    return check_definition(inspect.getsource(module), function.__name__)


def check_definition(source: str, name: str) -> Result:
    """Check one module-level function of ``source``.

    Only the function and the module-level definitions it depends on, directly
    or not, are checked; everything else in the module is ignored.
    """
    tree = ast.parse(source)
    items = {
        (n.target.id if isinstance(n, ast.AnnAssign) else n.name): n  # type: ignore[union-attr]
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
        or (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name))
    }
    if not isinstance(items.get(name), ast.FunctionDef):
        raise ValueError(f"'{name}' is not a function defined at the top level of the module")
    needed: set[str] = set()
    todo = [name]
    while todo:
        current = todo.pop()
        if current in needed:
            continue
        needed.add(current)
        todo.extend(n.id for n in ast.walk(items[current]) if isinstance(n, ast.Name) and n.id in items)
    imports = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "dataclasses"]
    kept = [n for n in tree.body if any(n is items[dependency] for dependency in needed)]
    reduced = ast.Module(body=imports[:1] + kept, type_ignores=[])
    syntax = _Syntax()
    syntax.module(reduced)
    for verdict in ("reject-syntax", "omitted"):
        for diagnostic in syntax.found:
            if diagnostic.verdict == verdict:
                return _result(diagnostic)
    try:
        _Typing(reduced).module(reduced)
    except _Reject as reject:
        return _result(reject.diagnostic)
    return Result("accept")
