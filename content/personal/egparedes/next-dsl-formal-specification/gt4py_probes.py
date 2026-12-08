"""Replayable probes of gt4py.next behaviour for the formal-specification plan.

Each probe is a small module that is written to a temporary directory and
imported, so that gt4py can retrieve its source. Importing it is the
*decoration* stage. If the module defines ``run(backend)``, that function is
then called once for field-level embedded execution (``backend=None``) and once
for ``gtx.itir_python``.

Usage (gt4py must be installed in the interpreter used)::

    GT4PY_BUILD_JOBS=2 GT4PY_BUILD_JOBS_MODE=thread python gt4py_probes.py [--json out.json] [id-prefix ...]

The script prints one Markdown table row per probe. It makes no assertions:
the recorded outcome is the result.
"""

from __future__ import annotations

import argparse
import importlib
import json
import pathlib
import re
import sys
import tempfile
import textwrap
import warnings

ENV = '''
import dataclasses
import numpy as np
import gt4py.next as gtx
from gt4py.next import Field, Dims, float64, float32, int64, int32, where, astype, broadcast

I = gtx.Dimension("I")
K = gtx.Dimension("K", kind=gtx.DimensionKind.VERTICAL)
FF = Field[Dims[I], float64]
FL = Field[Dims[I], int64]
FB = Field[Dims[I], bool]
FK = Field[Dims[K], float64]


def fld(values, dtype=float64, dim=I):
    return gtx.as_field([dim], np.asarray(values, dtype=dtype))


def call(op, *args, backend, dtype=float64, n=3, dim=I):
    """Call ``op`` writing into a fresh field; return its values and dtype."""
    out = gtx.as_field([dim], np.zeros(n, dtype=dtype))
    with np.errstate(all="ignore"):
        op.with_backend(backend)(*args, out=out)
    return out.asnumpy().tolist(), str(out.asnumpy().dtype)
'''

# (id, what is being checked, source). Sources start with the shared environment.
PROBES: list[tuple[str, str, str]] = []


def probe(pid: str, claim: str, src: str) -> None:
    PROBES.append((pid, claim, "from probe_env import *\n" + textwrap.dedent(src)))


# --- A. The shared scalar core as stated in the plan (expected: accepted) ---------

probe(
    "A1",
    "Scalar function with an annotated scalar local, called from a field operator",
    """
    @gtx.field_operator
    def core(x: float, y: float) -> float:
        z: float = x * y
        return z + x

    @gtx.field_operator
    def use(a: FF, x: float) -> FF:
        return a + core(x, 2.0)

    def run(backend):
        return call(use, fld([1, 2, 3]), 3.0, backend=backend)
    """,
)

probe(
    "A2",
    "`if`/`else` on a scalar bool with a return in every branch",
    """
    @gtx.field_operator
    def core(x: float) -> float:
        if x > 0.0:
            return x
        else:
            return -x

    @gtx.field_operator
    def use(a: FF, x: float) -> FF:
        return a + core(x)

    def run(backend):
        return call(use, fld([1, 2, 3]), -3.0, backend=backend)
    """,
)

probe(
    "A3",
    "`not`, comparison and conditional expression on scalars",
    """
    @gtx.field_operator
    def core(x: float, c: bool) -> float:
        return x if not c else x * 2.0

    @gtx.field_operator
    def use(a: FF, x: float, c: bool) -> FF:
        return a + core(x, c)

    def run(backend):
        return call(use, fld([1, 2, 3]), 3.0, True, backend=backend)
    """,
)

probe(
    "A4",
    "Tuple parameter indexed with a literal",
    """
    @gtx.field_operator
    def core(t: tuple[float, float]) -> float:
        return t[0] + t[1]

    @gtx.field_operator
    def use(a: FF, x: float) -> FF:
        return a + core((x, 2.0))

    def run(backend):
        return call(use, fld([1, 2, 3]), 3.0, backend=backend)
    """,
)

probe(
    "A5",
    "Module-level data-only dataclass: construction and field access",
    """
    @dataclasses.dataclass
    class P:
        x: float
        y: float

    @gtx.field_operator
    def mk(x: float) -> P:
        return P(x, 2.0)

    @gtx.field_operator
    def core(p: P) -> float:
        return p.x + p.y

    @gtx.field_operator
    def use(a: FF, x: float) -> FF:
        return a + core(mk(x))

    def run(backend):
        return call(use, fld([1, 2, 3]), 3.0, backend=backend)
    """,
)

probe(
    "A6",
    "Scalar core used as a scan body",
    """
    @gtx.scan_operator(axis=K, forward=True, init=0.0)
    def s(carry: float, x: float) -> float:
        y: float = carry + x
        return y if y > 0.0 else 0.0

    def run(backend):
        return call(s, fld([1, -5, 3], dim=K), backend=backend, dim=K)
    """,
)

probe(
    "A7",
    "`int` parameters with same-type arithmetic and no literals; the Python int `3` is passed",
    """
    @gtx.field_operator
    def core(x: int, y: int) -> int:
        return x * y - x

    @gtx.field_operator
    def use(a: FL, x: int) -> FL:
        return a + core(x, x)

    def run(backend):
        return call(use, fld([1, 2, 3], int64), 3, backend=backend, dtype=int64)
    """,
)

for _pid, _what, _value in [
    ("A7b", "`np.int64(3)`", "np.int64(3)"),
    ("A7c", "the Python int `2**40`", "2**40"),
]:
    probe(
        _pid,
        f"As A7, passing {_what} for the `int` parameter",
        f"""
    @gtx.field_operator
    def use(a: FL, x: int) -> FL:
        return a + x

    def run(backend):
        return call(use, fld([1, 2, 3], int64), {_value}, backend=backend, dtype=int64)
    """,
    )

probe(
    "A8",
    "gt4py style: unannotated name bound in both branches, used after the `if`",
    """
    @gtx.field_operator
    def core(x: float, c: bool) -> float:
        if c:
            y = x
        else:
            y = -x
        return y
    """,
)

probe(
    "A9",
    "Local annotated with the gt4py dtype name `float64` instead of `float`",
    """
    @gtx.field_operator
    def core(x: float64) -> float64:
        z: float64 = x * x
        return z
    """,
)

# --- B. Rejections that extensions E1-E5 are meant to remove ------------------------

probe(
    "B1a",
    "E1: `and` on scalar bools",
    """
    @gtx.field_operator
    def core(a: bool, b: bool) -> bool:
        return a and b
    """,
)

probe(
    "B1b",
    "E1: `or` on scalar bools",
    """
    @gtx.field_operator
    def core(a: bool, b: bool) -> bool:
        return a or b
    """,
)

probe(
    "B1c",
    "`&` on scalar bools (gt4py's connective; not PurePy)",
    """
    @gtx.field_operator
    def core(a: bool, b: bool) -> bool:
        return a & b
    """,
)

probe(
    "B2",
    "E2: bare declaration `y: float`, then one assignment per branch",
    """
    @gtx.field_operator
    def core(x: float, c: bool) -> float:
        y: float
        if c:
            y = x
        else:
            y = -x
        return y
    """,
)

probe(
    "B3a",
    "E3: `x + 1` with `x: int`",
    """
    @gtx.field_operator
    def core(x: int) -> int:
        return x + 1
    """,
)

probe(
    "B3b",
    "E3: `x + 1` with `x: int32`",
    """
    @gtx.field_operator
    def core(x: int32) -> int32:
        return x + 1
    """,
)

probe(
    "B3c",
    "E3: `x + 1` with `x: float` (PurePy accepts through int <: float)",
    """
    @gtx.field_operator
    def core(x: float) -> float:
        return x + 1
    """,
)

probe(
    "B3d",
    "E3: `a + 1` with an int64 field",
    """
    @gtx.field_operator
    def f(a: FL) -> FL:
        return a + 1
    """,
)

probe(
    "B3e",
    "E3: `x + 1.0` with `x: float32`",
    """
    @gtx.field_operator
    def core(x: float32) -> float32:
        return x + 1.0
    """,
)

probe(
    "B4",
    "E4: undecorated function as callee",
    """
    def helper(x: float) -> float:
        return x * 2.0

    @gtx.field_operator
    def use(a: FF, x: float) -> FF:
        return a + helper(x)

    def run(backend):
        return call(use, fld([1, 2, 3]), 3.0, backend=backend)
    """,
)

probe(
    "B5a",
    "E5: scalar-parameter operator called with a field inside a field operator",
    """
    @gtx.field_operator
    def core(x: float) -> float:
        return x * 2.0

    @gtx.field_operator
    def use(a: FF) -> FF:
        return core(a)
    """,
)

probe(
    "B5b",
    "E5: scalar-parameter operator called from Python with a field argument",
    """
    @gtx.field_operator
    def core(x: float) -> float:
        return x * 2.0

    def run(backend):
        return call(core, fld([1, 2, 3]), backend=backend)
    """,
)

probe(
    "B5c",
    "Scalar-returning operator called from Python with scalars, writing a field",
    """
    @gtx.field_operator
    def core(x: float) -> float:
        return x * 2.0

    def run(backend):
        return call(core, 3.0, backend=backend)
    """,
)

probe(
    "B6",
    "Module-qualified builtin call `gtx.where(...)`",
    """
    @gtx.field_operator
    def f(m: FB, a: FF) -> FF:
        return gtx.where(m, a, a + a)
    """,
)

for _pid, _what, _body in [
    ("B7a", "`assert` statement", "assert x > 0.0\n        return x"),
    ("B7b", "`match` statement", "match x:\n            case _:\n                return x"),
    ("B7c", "lambda", "g = lambda v: v\n        return x"),
    ("B7d", "list comprehension", "ys = [x for _ in (1, 2)]\n        return x"),
    ("B7e", "nested `def`", "def g(v: float) -> float:\n            return v\n        return x"),
    ("B7f", "augmented assignment", "y = x\n        y += x\n        return y"),
    ("B7g", "`while` loop", "while x > 0.0:\n            pass\n        return x"),
    ("B7h", "chained comparison", "return x if 0.0 < x < 1.0 else -x"),
    ("B7i", "rebinding a name (SSA style; PurePy rejects)", "y = x\n        y = y * 2.0\n        return y"),
    ("B7j", "tuple unpacking assignment", "a, b = (x, x)\n        return a + b"),
]:
    probe(
        _pid,
        f"Construct in a scalar function body: {_what}",
        f"""
    @gtx.field_operator
    def core(x: float) -> float:
        {_body}
    """,
    )

probe(
    "B8a",
    "`int / int` on scalars annotated as returning `int`",
    """
    @gtx.field_operator
    def core(x: int, y: int) -> int:
        return x / y
    """,
)

probe(
    "B8b",
    "`int / int` on scalars annotated as returning `float`",
    """
    @gtx.field_operator
    def core(x: int, y: int) -> float:
        return x / y
    """,
)

# --- C. Inputs the snapshot says fail with a crash rather than a DSL error ----------

probe(
    "C1",
    "Chained assignment `b = c = a`",
    """
    @gtx.field_operator
    def f(a: FF) -> FF:
        b = c = a
        return b + c
    """,
)

probe(
    "C2a",
    "Local annotated with `Field[Dims[I], float64]`",
    """
    @gtx.field_operator
    def f(a: FF) -> FF:
        b: Field[Dims[I], float64] = a + a
        return b
    """,
)

probe(
    "C2b",
    "Local annotated with a module-prefixed dtype `gtx.float64`",
    """
    @gtx.field_operator
    def f(x: float) -> float:
        y: gtx.float64 = x * x
        return y
    """,
)

probe(
    "C3",
    "Parent and child operators capture the same name with unequal values",
    """
    def make_child():
        factor = 1.0

        @gtx.field_operator
        def child(a: FF) -> FF:
            return a * factor

        return child

    child = make_child()

    def make_parent():
        factor = 2.0

        @gtx.field_operator
        def parent(a: FF) -> FF:
            return child(a) + factor

        return parent

    parent = make_parent()

    def run(backend):
        return call(parent, fld([1, 2, 3]), backend=backend)
    """,
)

# --- D. Cases where values may differ from Python or between execution modes --------

probe(
    "D1",
    "Integer `/` on int64 fields: static type and computed values",
    """
    @gtx.field_operator
    def f(a: FL, b: FL) -> FL:
        return a / b

    def run(backend):
        return call(f, fld([7, -7, 1], int64), fld([2, 2, 2], int64), backend=backend, dtype=int64)
    """,
)

probe(
    "D1c",
    "Integer `/` used before the write: `(a / b) * 2` with -7 and 2 (-6: truncated quotient; -7: float quotient)",
    """
    @gtx.field_operator
    def f(a: FL, b: FL) -> FL:
        return (a / b) * astype(2, int64)

    def run(backend):
        return call(f, fld([7, -7, 1], int64), fld([2, 2, 2], int64), backend=backend, dtype=int64)
    """,
)

probe(
    "D1b",
    "Integer `/` on int64 fields annotated as returning a float64 field",
    """
    @gtx.field_operator
    def f(a: FL, b: FL) -> FF:
        return a / b
    """,
)

probe(
    "D2a",
    "`//` with negative operands (Python: [3, -4, -4, 3])",
    """
    @gtx.field_operator
    def f(a: FL, b: FL) -> FL:
        return a // b

    def run(backend):
        return call(
            f, fld([7, -7, 7, -7], int64), fld([2, 2, -2, -2], int64), backend=backend, dtype=int64, n=4
        )
    """,
)

probe(
    "D2b",
    "`%` with negative operands (Python: [1, 1, -1, -1])",
    """
    @gtx.field_operator
    def f(a: FL, b: FL) -> FL:
        return a % b

    def run(backend):
        return call(
            f, fld([7, -7, 7, -7], int64), fld([2, 2, -2, -2], int64), backend=backend, dtype=int64, n=4
        )
    """,
)

probe(
    "D3a",
    "Float division by zero (Python raises ZeroDivisionError)",
    """
    @gtx.field_operator
    def f(a: FF, b: FF) -> FF:
        return a / b

    def run(backend):
        return call(f, fld([1.0, -1.0, 0.0]), fld([0.0, 0.0, 0.0]), backend=backend)
    """,
)

probe(
    "D3b",
    "Integer floor division by zero (Python raises ZeroDivisionError)",
    """
    @gtx.field_operator
    def f(a: FL, b: FL) -> FL:
        return a // b

    def run(backend):
        return call(f, fld([1, -1, 0], int64), fld([0, 0, 0], int64), backend=backend, dtype=int64)
    """,
)

probe(
    "D4",
    "int64 overflow: (2**63 - 1) + 1 (Python: 9223372036854775808)",
    """
    @gtx.field_operator
    def f(a: FL, b: FL) -> FL:
        return a + b

    def run(backend):
        return call(f, fld([2**63 - 1], int64), fld([1], int64), backend=backend, dtype=int64, n=1)
    """,
)

probe(
    "D5",
    "C6: `~b` with a Python `True` passed for a zero-dimensional bool field (Python: ~True == -2)",
    """
    @gtx.field_operator
    def complement(b: Field[[], bool]) -> Field[[], bool]:
        return ~b

    def run(backend):
        out = gtx.as_field([], np.array(False))
        complement.with_backend(backend)(True, out=out)
        return out.asnumpy().tolist()
    """,
)

probe(
    "D6a",
    "C6: `not` on a scalar bool",
    """
    @gtx.field_operator
    def core(b: bool) -> bool:
        return not b
    """,
)

probe(
    "D6b",
    "C6: `not` on a bool field",
    """
    @gtx.field_operator
    def f(m: FB) -> FB:
        return not m

    def run(backend):
        return call(f, fld([True, False, True], bool), backend=backend, dtype=bool)
    """,
)

probe(
    "D6c",
    "C6: `~` on a scalar bool inside an operator (Python: ~True == -2)",
    """
    @gtx.field_operator
    def core(b: bool) -> bool:
        return ~b

    @gtx.field_operator
    def use(m: FB, b: bool) -> FB:
        return m & core(b)

    def run(backend):
        return call(use, fld([True, False, True], bool), False, backend=backend, dtype=bool)
    """,
)

probe(
    "D7",
    "C5: int64 field `**` int64 field with a negative exponent (Python: 2 ** -1 == 0.5)",
    """
    @gtx.field_operator
    def f(a: FL, b: FL) -> FL:
        return a ** b

    def run(backend):
        return call(f, fld([2, 2], int64), fld([3, -1], int64), backend=backend, dtype=int64, n=2)
    """,
)


def _describe(exc: BaseException) -> str:
    kinds = [c.__name__ for c in type(exc).__mro__ if c.__name__ in ("DSLError", "GT4PyError")]
    text = " ".join(str(exc).split())
    text = re.sub(r"\s*File \"[^\"]*\".*", "", text)
    text = re.sub(r"/[^\s'\"]*/", "", text)
    label = type(exc).__name__ + (f" ({kinds[0]})" if kinds and kinds[0] != type(exc).__name__ else "")
    return f"{label}: {text[:150]}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=pathlib.Path)
    parser.add_argument("--gtfn", action="store_true", help="also run on gtx.gtfn_cpu (needs CMake, Ninja, Boost)")
    parser.add_argument("prefixes", nargs="*")
    args = parser.parse_args()

    warnings.simplefilter("ignore")
    import gt4py
    import gt4py.next as gtx

    backends = [("embedded", None), ("itir_python", gtx.itir_python)]
    if args.gtfn:
        backends.append(("gtfn", gtx.gtfn_cpu))
    columns = ["id", "claim", "decorate"] + [label for label, _ in backends]
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        (root / "probe_env.py").write_text(ENV)
        sys.path.insert(0, tmp)
        for pid, claim, src in PROBES:
            if args.prefixes and not any(pid.startswith(p) for p in args.prefixes):
                continue
            name = f"probe_{pid}"
            (root / f"{name}.py").write_text(src)
            record = {"id": pid, "claim": claim, "decorate": "ok", **{label: "" for label, _ in backends}}
            try:
                module = importlib.import_module(name)
            except Exception as exc:
                record["decorate"] = _describe(exc)
            else:
                if hasattr(module, "run"):
                    for label, backend in backends:
                        try:
                            record[label] = repr(module.run(backend))
                        except Exception as exc:
                            record[label] = _describe(exc)
            results.append(record)
            cells = [record[k].replace("|", "\\|") for k in columns]
            print("| " + " | ".join(cells) + " |", flush=True)

    if args.json:
        args.json.write_text(json.dumps({"gt4py": gt4py.__version__, "results": results}, indent=2))


if __name__ == "__main__":
    main()
