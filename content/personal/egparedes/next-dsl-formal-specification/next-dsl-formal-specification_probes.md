---
title: "Probe record: gt4py.next and PurePy behaviour behind the formal-specification plan"
author: egparedes
tags: [documentation, dsl, specification, purepy, conformance, frontend, type-system, field-operators, scan, embedded, validation]
created: 2026-12-07
status: draft
---

> **Context.** Appendix to
> [[personal/egparedes/next-dsl-formal-specification/next-dsl-formal-specification|the formal-specification work plan]].
> It records the phase-0 probes of the gt4py and PurePy behaviour that the plan and the
> [[personal/egparedes/next-dsl-formal-specification/next-dsl-formal-specification_purepy-compatibility|compatibility appendix]]
> rely on. Where this record and those documents differ, this record is right.

## gt4py: what was run

- **gt4py:** `f3b3ab28ecfc4de6ef914d6e7bed17a5447fd43f` (the snapshot's baseline),
  reported version `1.2.3.post5+f3b3ab28e`, installed from a clean clone.
- **Environment:** CPython 3.12.13, NumPy 2.5.5, Linux x86-64.
- **Script:** `gt4py_probes.py`, next to this file. It holds 54 probes. Each is a
  small module that is imported (the *decoration* stage) and, where it defines
  `run`, executed with field-level embedded execution, with `gtx.itir_python`
  and, with `--gtfn`, with `gtx.gtfn_cpu`.
- **Command:**
  `GT4PY_BUILD_JOBS=2 GT4PY_BUILD_JOBS_MODE=thread python gt4py_probes.py --gtfn --json results.json`
- **gtfn toolchain (run of 2026-12-08):** GCC 13.3.0, CMake and Ninja from
  PyPI, Boost 1.86.0 headers through `BOOST_ROOT`; gt4py's default release
  build (`-O3`). 24 of the 54 probes reach an execution stage.
- **Not run:** DaCe, GPU and JAX backends; the gt4py test suite. Nothing
  here says anything about those paths.

The script makes no assertions. The table at the end is its output, with two
long type dumps shortened.

## gt4py: findings

### Confirmed

- **The shared core is accepted and runs** on both paths: annotated scalar
  locals, `if`/`else` with returns, `not`, comparisons, conditional
  expressions, tuple indexing, a module-level dataclass, and a scalar scan body
  (A1–A6).
- **E1, E2 and E3 address real rejections**, each reported as a `DSLError`:
  `and`/`or` (B1a, B1b), a bare declaration (B2), and a literal next to
  `int`, `float`, an `int64` field or `float32` (B3a, B3c, B3d, B3e).
- **E5 addresses a real rejection** inside the DSL: a scalar-parameter operator
  cannot be called with a field (B5a).
- **The crash cases are crashes.** Chained assignment raises `AssertionError`
  (C1). A local annotated with `Field[...]` or `gtx.float64` raises
  `NameError` (C2a, C2b). Same-named captures with unequal values run on
  embedded and raise `NotImplementedError` on `itir_python` (C3).
- **Integer `/` keeps an integer static type** (B8a, B8b, D1b). At run time, on
  both probed paths, the quotient is a float that is truncated only when it is
  written to an integer field: `-7 / 2` written directly gives `-3` (D1), but
  `(-7 / 2) * 2` gives `-7`, not `-6` (D1c). The static type and the computed
  value disagree. gtfn does integer division and gives `-6` (D1c).
- **C6 is reproduced.** `~b` with a Python `True` passed for a
  zero-dimensional bool field gives `True` on embedded and `False` on
  `itir_python` (D5). `not field` is accepted at decoration, raises
  `TypeError` on embedded and computes the negation on `itir_python` (D6b).
- **`int64` overflow wraps** on both paths, with no error (D4). The harness
  suppresses NumPy warnings, so a warning would not show here.

### Corrected

| Earlier statement | What the probes show |
|---|---|
| gt4py rejects a plain function as a callee | The frontend accepts it at decoration. Embedded runs it as ordinary Python. `itir_python` fails during lowering with `EveValueError`, which is a crash, not a DSL error (B4). |
| `//` and `%` on negative operands are backend-dependent | True, but only for gtfn. On embedded and `itir_python` both follow Python's floor rule for the tested inputs (D2a, D2b). On gtfn `//` does not compile and `%` takes the sign of the dividend. |
| Division by zero yields an IEEE value or raises | Float division gives `inf`, `-inf` and `nan` on both paths (D3a). Integer `//` by zero gives `0` on both paths with no error (D3b; NumPy warnings are suppressed by the harness). |
| Local annotations work only for builtin scalars | `float64`, a DSL builtin name, also works as a local annotation (A9). `gtx.float64` and `Field[...]` do not (C2a, C2b). |

### New

- **Literal width also bites at the host boundary.** Passing the Python int
  `3` for a parameter annotated `int` works on embedded and is rejected by
  `itir_python` with a `DSLError`, because `3` is typed `int32` and the
  parameter is `int64`. `np.int64(3)` and `2**40` are accepted (A7, A7b,
  A7c).
- **Embedded already lifts by accident.** A scalar-parameter operator called
  from Python with a field computes elementwise on embedded and raises a bare
  `AssertionError` on `itir_python` (B5b). The same split occurs when a
  scalar-returning operator writes into a field (B5c).
- **A misattributed diagnostic.** A nested `def` with an annotated parameter
  is rejected as `MissingParameterAnnotationError` (B7e). The rejection is
  right; the stated reason is not.
- **A negative integer exponent raises `ValueError`** from NumPy on both paths
  (D7).
- **Accepted, and outside PurePy:** `&` on scalar bools (B1c), rebinding a name
  (B7i), tuple unpacking (B7j), and an unannotated name bound in both branches
  and used afterwards (A8).

### gtfn

gtfn agrees with `itir_python` on 19 of the 24 probes that reach execution,
including the five failures that come from the shared lowering (A7, B4, B5b,
B5c, C3), float division by zero, `int64` overflow and `~` on a Python
`True`. It differs on five:

| Probe | Embedded and `itir_python` | gtfn |
|---|---|---|
| D1c, `(-7 / 2) * 2` on `int64` | `-7` (float quotient) | `-6` (truncating integer division) |
| D2a, `//` on `int64` | Python's floor result | `CompilationError`: the generated C++ does not compile. The gtfn code generator has no entry for `floordiv`; the cause is inferred from the source, the compiler message was not kept |
| D2b, `%` with negative operands | `[1, 1, -1, -1]` (sign of the divisor, as Python) | `[1, -1, 1, -1]` (sign of the dividend, as C++) |
| D3b, `//` by zero | `0` | `CompilationError`, as D2a |
| D7, `2 ** -1` on `int64` | `ValueError` | `0`, with no error |

Direct writes of integer `/` agree on all three paths (D1), because the float
quotient is truncated toward zero on write; the difference only shows when the
quotient is used first.

## Consequences for the plan

1. **E4 changes character.** It is not a new feature on every path: it turns
   accidental frontend acceptance into a specified rule and fixes the lowering
   failure.
2. **E3 must cover call arguments** at the host boundary, not only literals in
   the source.
3. **E5 has an accidental precedent** in embedded execution; the rule should
   make both paths agree.
4. **The verdict protocol is justified by observation.** Seven probes end in a
   crash on at least one path: C1, C2a, C2b, C3, B4, B5b and B5c.
5. **The edge-case list (E6) changes.** `//` and `%` agree with Python on
   embedded and `itir_python`; on gtfn `//` does not compile and `%` follows
   C++. Integer division by zero returning `0`, integer `/` computing a float
   under an integer static type on two paths and truncating on gtfn, and
   integer `**` with a negative exponent are added.
6. **Attribution tests have a first target:** the diagnostic in B7e.

## gt4py: full results

"ok" in the decoration column means the module imported without error. A dash
means the probe has no `run` function or did not reach that stage. Values are
shown as `(values, dtype)`.

| Id | What is checked | Decoration | Embedded | `itir_python` | gtfn |
|---|---|---|---|---|---|
| A1 | Scalar function with an annotated scalar local, called from a field operator | ok | ([10.0, 11.0, 12.0], 'float64') | ([10.0, 11.0, 12.0], 'float64') | ([10.0, 11.0, 12.0], 'float64') |
| A2 | `if`/`else` on a scalar bool with a return in every branch | ok | ([4.0, 5.0, 6.0], 'float64') | ([4.0, 5.0, 6.0], 'float64') | ([4.0, 5.0, 6.0], 'float64') |
| A3 | `not`, comparison and conditional expression on scalars | ok | ([7.0, 8.0, 9.0], 'float64') | ([7.0, 8.0, 9.0], 'float64') | ([7.0, 8.0, 9.0], 'float64') |
| A4 | Tuple parameter indexed with a literal | ok | ([6.0, 7.0, 8.0], 'float64') | ([6.0, 7.0, 8.0], 'float64') | ([6.0, 7.0, 8.0], 'float64') |
| A5 | Module-level data-only dataclass: construction and field access | ok | ([6.0, 7.0, 8.0], 'float64') | ([6.0, 7.0, 8.0], 'float64') | ([6.0, 7.0, 8.0], 'float64') |
| A6 | Scalar core used as a scan body | ok | ([1.0, 0.0, 3.0], 'float64') | ([1.0, 0.0, 3.0], 'float64') | ([1.0, 0.0, 3.0], 'float64') |
| A7 | `int` parameters with same-type arithmetic and no literals; the Python int `3` is passed | ok | ([7, 8, 9], 'int64') | DSLError: Invalid call to 'use'. Invalid call to function of type 'FieldOperatorType(… | as `itir_python` |
| A7b | As A7, passing `np.int64(3)` for the `int` parameter | ok | ([4, 5, 6], 'int64') | ([4, 5, 6], 'int64') | ([4, 5, 6], 'int64') |
| A7c | As A7, passing the Python int `2**40` for the `int` parameter | ok | ([1099511627777, 1099511627778, 1099511627779], 'int64') | ([1099511627777, 1099511627778, 1099511627779], 'int64') | ([1099511627777, 1099511627778, 1099511627779], 'int64') |
| A8 | gt4py style: unannotated name bound in both branches, used after the `if` | ok | — | — | — |
| A9 | Local annotated with the gt4py dtype name `float64` instead of `float` | ok | — | — | — |
| B1a | E1: `and` on scalar bools | UnsupportedPythonFeatureError (DSLError): Unsupported Python syntax: logical operators `and`, `or`. | — | — | — |
| B1b | E1: `or` on scalar bools | UnsupportedPythonFeatureError (DSLError): Unsupported Python syntax: logical operators `and`, `or`. | — | — | — |
| B1c | `&` on scalar bools (gt4py's connective; not PurePy) | ok | — | — | — |
| B2 | E2: bare declaration `y: float`, then one assignment per branch | DSLError: Variable declaration without assignment is not allowed. | — | — | — |
| B3a | E3: `x + 1` with `x: int` | DSLError: Could not promote 'int64' and 'int32' to common type in call to '+'. | — | — | — |
| B3b | E3: `x + 1` with `x: int32` | ok | — | — | — |
| B3c | E3: `x + 1` with `x: float` (PurePy accepts through int <: float) | DSLError: Could not promote 'float64' and 'int32' to common type in call to '+'. | — | — | — |
| B3d | E3: `a + 1` with an int64 field | DSLError: Could not promote 'Field[[I], int64]' and 'int32' to common type in call to '+'. | — | — | — |
| B3e | E3: `x + 1.0` with `x: float32` | DSLError: Could not promote 'float32' and 'float64' to common type in call to '+'. | — | — | — |
| B4 | E4: undecorated function as callee | ok | ([7.0, 8.0, 9.0], 'float64') | EveValueError: Symbols {SymbolRef('helper')} not found. | EveValueError: Symbols {SymbolRef('helper')} not found. |
| B5a | E5: scalar-parameter operator called with a field inside a field operator | DSLError: Invalid argument types in call to 'core'. … | — | — | — |
| B5b | E5: scalar-parameter operator called from Python with a field argument | ok | ([2.0, 4.0, 6.0], 'float64') | AssertionError:  | AssertionError:  |
| B5c | Scalar-returning operator called from Python with scalars, writing a field | ok | ([6.0, 6.0, 6.0], 'float64') | AssertionError:  | AssertionError:  |
| B6 | Module-qualified builtin call `gtx.where(...)` | DSLError: Functions can only be called directly. | — | — | — |
| B7a | Construct in a scalar function body: `assert` statement | UnsupportedPythonFeatureError (DSLError): Unsupported Python syntax: 'assert' statement. | — | — | — |
| B7b | Construct in a scalar function body: `match` statement | UnsupportedPythonFeatureError (DSLError): Unsupported Python syntax: 'match' statement. | — | — | — |
| B7c | Construct in a scalar function body: lambda | UnsupportedPythonFeatureError (DSLError): Unsupported Python syntax: 'lambda' expression. | — | — | — |
| B7d | Construct in a scalar function body: list comprehension | UnsupportedPythonFeatureError (DSLError): Unsupported Python syntax: list comprehension. | — | — | — |
| B7e | Construct in a scalar function body: nested `def` | MissingParameterAnnotationError (DSLError): Parameter 'v' is missing type annotations. | — | — | — |
| B7f | Construct in a scalar function body: augmented assignment | UnsupportedPythonFeatureError (DSLError): Unsupported Python syntax: 'ast.AugAssign'. | — | — | — |
| B7g | Construct in a scalar function body: `while` loop | UnsupportedPythonFeatureError (DSLError): Unsupported Python syntax: 'while' loop. | — | — | — |
| B7h | Construct in a scalar function body: chained comparison | DSLError: Comparison chains are not allowed. Please replace 0.0 < x < 1.0 by (0.0 < x) & (x < 1.0) | — | — | — |
| B7i | Construct in a scalar function body: rebinding a name (SSA style; PurePy rejects) | ok | — | — | — |
| B7j | Construct in a scalar function body: tuple unpacking assignment | ok | — | — | — |
| B8a | `int / int` on scalars annotated as returning `int` | ok | — | — | — |
| B8b | `int / int` on scalars annotated as returning `float` | DSLError: Annotated return type does not match deduced return type: annotation is 'float64', got 'int64'. | — | — | — |
| C1 | Chained assignment `b = c = a` | AssertionError:  | — | — | — |
| C2a | Local annotated with `Field[Dims[I], float64]` | NameError: name 'Dims' is not defined | — | — | — |
| C2b | Local annotated with a module-prefixed dtype `gtx.float64` | NameError: name 'gtx' is not defined | — | — | — |
| C3 | Parent and child operators capture the same name with unequal values | ok | ([3.0, 4.0, 5.0], 'float64') | NotImplementedError: Using closure vars with same name but different value across functions is not implemented yet. Collisions: 'factor'. | as `itir_python` |
| D1 | Integer `/` on int64 fields: static type and computed values | ok | ([3, -3, 0], 'int64') | ([3, -3, 0], 'int64') | ([3, -3, 0], 'int64') |
| D1c | Integer `/` used before the write: `(a / b) * 2` with -7 and 2 (-6: truncated quotient; -7: float quotient) | ok | ([7, -7, 1], 'int64') | ([7, -7, 1], 'int64') | ([6, -6, 0], 'int64') |
| D1b | Integer `/` on int64 fields annotated as returning a float64 field | DSLError: Annotated return type does not match deduced return type: annotation is 'Field[[I], float64]', got 'Field[[I], int64]'. | — | — | — |
| D2a | `//` with negative operands (Python: [3, -4, -4, 3]) | ok | ([3, -4, -4, 3], 'int64') | ([3, -4, -4, 3], 'int64') | CompilationError (GT4PyError) |
| D2b | `%` with negative operands (Python: [1, 1, -1, -1]) | ok | ([1, 1, -1, -1], 'int64') | ([1, 1, -1, -1], 'int64') | ([1, -1, 1, -1], 'int64') |
| D3a | Float division by zero (Python raises ZeroDivisionError) | ok | ([inf, -inf, nan], 'float64') | ([inf, -inf, nan], 'float64') | ([inf, -inf, nan], 'float64') |
| D3b | Integer floor division by zero (Python raises ZeroDivisionError) | ok | ([0, 0, 0], 'int64') | ([0, 0, 0], 'int64') | CompilationError (GT4PyError) |
| D4 | int64 overflow: (2**63 - 1) + 1 (Python: 9223372036854775808) | ok | ([-9223372036854775808], 'int64') | ([-9223372036854775808], 'int64') | ([-9223372036854775808], 'int64') |
| D5 | C6: `~b` with a Python `True` passed for a zero-dimensional bool field (Python: ~True == -2) | ok | True | False | False |
| D6a | C6: `not` on a scalar bool | ok | — | — | — |
| D6b | C6: `not` on a bool field | ok | TypeError: The truth value of a Field is ambiguous. For one element Fields use '.as_scalar()'. | ([False, True, False], 'bool') | ([False, True, False], 'bool') |
| D6c | C6: `~` on a scalar bool inside an operator (Python: ~True == -2) | ok | ([True, False, True], 'bool') | ([True, False, True], 'bool') | ([True, False, True], 'bool') |
| D7 | C5: int64 field `**` int64 field with a negative exponent (Python: 2 ** -1 == 0.5) | ok | ValueError: Integers to negative integer powers are not allowed. | ValueError: Integers to negative integer powers are not allowed. | ([8, 0], 'int64') |

## PurePy: what was checked

- **Version.** The specification is now at v0.27.12; the compatibility analysis
  used v0.27.9. A diff of the specification sources between the two tags shows
  no change to the grammar, the operator table, subtyping, the assignment
  rules, the predefined modules, the exclusion tables, or the description of
  the conformance suite. One sentence of the conformance definition changed: it
  no longer requires an implementation to accept *exactly* the well-formed
  programs. The plan therefore pins v0.27.12.
- **Reference implementation.** A `purepy` type checker and interpreter is
  public, as a wheel attached to the releases of
  [isabelle-purepy](https://github.com/purepy-org/isabelle-purepy)
  (`purepy-0.27.12-py3-none-any.whl`). `purepy --check file.py` checks and
  `purepy file.py` runs. The package named `purepy` on PyPI is an unrelated
  project.
- **Conformance suite.** `purepy-conformance` 0.27.12, from the releases of
  [purepy-spec](https://github.com/purepy-org/purepy-spec), holds 896 tests. A
  test is one `name.py`, or a directory with `main.py` and helper modules, with
  the expected outcome in companion files. Run twice in this environment, the suite
  passed 896 of 896 with plain Python and mypy 2.4.1
  (`purepy-conformance --python-mode`), and 896 of 896 with `purepy` as checker
  and interpreter.
- **Exit statuses of `purepy`.** 0 accepted, 1 outside the syntax, 3 ill-formed,
  4 undefined behaviour, 5 excluded from this version. Its README also lists 6
  (stuck) and 7 (fuel exhausted).
- **One program per directory.** By default `purepy --check file.py` checks
  every module in the directory of the file, so an unrelated file next to it
  can make the check fail. `--module` checks the named module only. The
  conformance runner copies each test into its own temporary directory before
  checking it.

## PurePy: probes of the core

Script: `purepy_probes.py`, next to this file, run as
`python purepy_probes.py path/to/purepy` with `purepy` 0.27.12 and CPython
3.12. Each cell is the exit status and the last line of output.

Every statement the compatibility appendix makes about these cases holds:

- The constructs of extensions E1–E4 are valid PurePy and give Python's result
  (P01–P04, P09).
- `int / int` is a `float` (P05, P06), `//` floors (P07), and division by zero
  raises (P08).
- `&`, `~` and unpacking are "excluded from this version", exit status 5
  (P13, P14, P17).
- Rebinding and unannotated locals are ill-formed, exit status 3 (P15, P16).
- Rejections name the rule, for example `[typing-rejects, rule assign, Figure 3.3–1]`.

| Id | Program | `purepy --check` | `purepy` | Python |
|---|---|---|---|---|
| P01 | `and`, `or`, `not` on bools | 0: ok | 0: True | 0: True |
| P02 | Bare declaration, then one assignment per branch | 0: ok | 0: -2.0 | 0: -2.0 |
| P03 | `x + 1` with `x: int` | 0: ok | 0: 4 | 0: 4 |
| P04 | `x + 1` with `x: float` | 0: ok | 0: 4.0 | 0: 4.0 |
| P05 | `int / int` returning `float` | 0: ok | 0: -3.5 | 0: -3.5 |
| P06 | `int / int` returning `int` | 3: 2:11: expected type int, given float [typing-rejects, rule return, Figure 3.3–1] | 3: 2:11: expected type int, given float [typing-rejects, rule return, Figure 3.3–1] | 0: -3.5 |
| P07 | `-7 // 2` | 0: ok | 0: -4 | 0: -4 |
| P08 | Float division by zero | 0: ok | 1: ZeroDivisionError | 1: ZeroDivisionError: float division by zero |
| P09 | Plain function calling a plain function | 0: ok | 0: 3.0 | 0: 3.0 |
| P10 | Module-level dataclass: construction and field access | 0: ok | 0: 3.0 | 0: 3.0 |
| P11 | Tuple parameter indexed with a literal | 0: ok | 0: 3.0 | 0: 3.0 |
| P12 | Conditional expression with `not` | 0: ok | 0: 6.0 | 0: 6.0 |
| P13 | `&` on bools | 5: 2:11: binary operator '&' not allowed in PurePy (excluded from this version) [excluded-for-now] | 5: 2:11: binary operator '&' not allowed in PurePy (excluded from this version) [excluded-for-now] | 0: False |
| P14 | `~` on a bool | 5: 2:11: unary operator '~' not allowed in PurePy (excluded from this version) [excluded-for-now] | 5: 2:11: unary operator '~' not allowed in PurePy (excluded from this version) [excluded-for-now] | 0: -2 |
| P15 | Rebinding a declared name | 3: 3:4: 'y' is already assigned [typing-rejects, rule assign, Figure 3.3–1] | 3: 3:4: 'y' is already assigned [typing-rejects, rule assign, Figure 3.3–1] | 0: 2.0 |
| P16 | Unannotated local | 3: 2:4: 'y' is assigned but never declared [typing-rejects, rule assign, Figure 3.3–1] | 3: 2:4: 'y' is assigned but never declared [typing-rejects, rule assign, Figure 3.3–1] | 0: 2.0 |
| P17 | Unpacking assignment | 5: 2:4: unpacking assignment not allowed in PurePy (excluded from this version) [excluded-for-now] | 5: 2:4: unpacking assignment not allowed in PurePy (excluded from this version) [excluded-for-now] | 0: 2.0 |
