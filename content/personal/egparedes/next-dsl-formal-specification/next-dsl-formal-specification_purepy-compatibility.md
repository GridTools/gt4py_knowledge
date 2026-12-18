---
title: "Compatibility between the gt4py.next DSL and PurePy"
author: egparedes
tags: [documentation, dsl, specification, formal-semantics, purepy, conformance, frontend, type-system, field-operators, scan, prior-art]
created: 2026-12-07
status: draft
---

> **Context.** Appendix to
> [[personal/egparedes/next-dsl-formal-specification/next-dsl-formal-specification|the formal-specification work plan]].
> It compares the `gt4py.next` DSL, as described by the
> [[personal/egparedes/next-dsl-documentation/next-dsl-documentation_specification|specification snapshot]]
> at gt4py `f3b3ab28`, with the
> [PurePy Language Specification v0.27.9](https://purepy-org.github.io/purepy-spec/v0.27.9/PurePy-spec.pdf).
> Every gt4py statement here is read from the snapshot's rules. C-numbers refer
> to the snapshot's conflict register. Claims that were later probed are listed
> in the plan's probe record; where the two differ, the probe record is right.

## Summary

- The two languages share a philosophy and almost no usable syntax. No gt4py
  module is a valid PurePy program.
- gt4py cannot be a superset of PurePy without ceasing to be a stencil DSL.
- A shared core where both accept the code and give it the same meaning is a
  sound target. Today it is too small to use; five small changes on the gt4py
  side would make it useful.
- PurePy's method (named rules, exclusion tables, a conformance suite with
  attributed rejections) transfers to gt4py regardless of the language overlap.

## Two different kinds of thing

- **Unit.** PurePy specifies whole programs: a set of modules with top-level
  statements. Only `builtins`, `sys`, `typing` and `dataclasses` can be
  imported, `@dataclass` is the only decorator, and `import a as b` is not
  available. The gt4py DSL is the body of decorated functions inside ordinary
  Python. The comparison is therefore between function bodies.
- **Relation to Python.** PurePy promises that every valid program is valid
  Python with the same runtime behaviour, and well typed under mypy. gt4py
  promises neither: integer `/` keeps an integer type (C14), integer literals
  are `int32` or `int64`, `~True` and `not field` differ from Python (C6), and
  embedded and compiled execution can disagree with each other (C2, C7, C21).

## Where they agree

| Topic | PurePy | gt4py.next |
|---|---|---|
| Purity | No mutation; a variable never changes value | Locals are immutable values; field operators are pure |
| `if` tests | Must be `bool` | Must be a scalar `bool` |
| Returns | Every path returns unless the return type is `None` | Every reachable path returns |
| Parameters | Annotations mandatory; no defaults, `*args`, keyword-only or positional-only | Annotations mandatory; ordinary parameters only (C12) |
| Loops, generators, `global`/`nonlocal`, `+=`, walrus, item and attribute assignment | Excluded by design | Rejected |
| Chained comparisons | Omitted from v0.27 | Rejected |
| Imports inside a function | Excluded | Rejected |
| Tuples | Fixed and heterogeneous | Fixed and heterogeneous |
| Records | Data-only `@dataclass`, no methods, no field defaults | Dataclass and named-tuple collections, no custom `__init__`, no defaults |
| `bool` and numbers | `bool` is not a subtype of `int` | `bool` is not an arithmetic dtype |

## Where they conflict

PurePy separates features "excluded by design" from those "omitted from this
version". The split shows which gaps could close as PurePy grows.

### gt4py code that PurePy excludes by design

1. **Reassignment and unannotated locals.** In PurePy a local is introduced by
   a declaration `x: T` or `x: T = e` and assigned at most once; a plain
   `x = e` only fills an earlier declaration. gt4py's usual style is
   unannotated `tmp = a + b` and SSA rebinding. gt4py's local annotations also
   work only for builtin scalars: `Dims`, a `gtx.` prefix or a dimension in a
   local annotation raises `NameError`. For a value holding a field, no binding
   style works in both languages.
2. **Values inside annotations.** `Field[Dims[I, K], float64]` puts
   `Dimension` objects in a type. PurePy annotations consist of classes,
   aliases and type parameters and must satisfy mypy.
3. **Programs.** `@program` writes into `out=` fields, so it is impure. Only
   field operators and scan bodies are candidates.
4. **Closure capture.** gt4py resolves names from live module and closure
   variables, with mode-dependent results (C11). PurePy resolves every name
   statically from immutable module bindings.

### gt4py code that PurePy v0.27 has not added yet

- `& | ^ ~`. These are gt4py's only Boolean connectives, since it rejects
  `and` and `or`.
- Unpacking assignment and starred targets.
- Methods and operator overloading. All field arithmetic, and `f(Off)`,
  `f(I + 1)` and `field[LocalDim(q)]`, depend on dunder methods of `Field` and
  `Dimension`. PurePy's operator table (Figure 3.2–6) is closed over builtin
  types.
- Library functions beyond `len`, `round` and `range`, so no `sqrt`, `where`
  or `neighbor_sum`.
- Type names used as values. A predefined name such as `float` cannot appear
  in an expression, so `int32(1)`, `float64(…)` and `astype(x, float64)` are
  unavailable. Those are gt4py's remedy for having no implicit promotion.

### PurePy code that gt4py rejects

- `and`, `or`, `assert`, `match`, lambdas, list and dictionary comprehensions,
  nested and mutually recursive `def`s, `print`, lists, dictionaries, strings,
  and PEP 695 generics.
- Module-qualified calls such as `mod.f(x)`.
- A bare declaration `x: T` followed by an assignment in each branch.

## Same code, different meaning

| Case | PurePy | gt4py.next |
|---|---|---|
| `x: float` plus the literal `1` | Accepted, because `int <: float` | Rejected, no implicit dtype promotion |
| `x: int` plus the literal `1` | Accepted | Rejected by the stated rules: `int` is `int64`, `1` is `int32` |
| `int / int` | `float` | Integer type (C14) |
| `int ** n` | `int` for a literal `n ≥ 0`, otherwise `float` | Base type returned directly (C5) |
| `//` and `%` with negative operands | Floor, as Python | Backend-dependent |
| Integer overflow | Cannot happen, `int` is unbounded | 64-bit |
| Division by zero | Raises | IEEE value or raises |
| Floating-point evaluation | Deterministic, a single NaN | Reordering allowed (snapshot §4.1) |

The first four rows surface as type errors in one language or the other. The
last four can produce different numbers without any error.

## Can gt4py be a superset of PurePy?

The chain `PurePy ⊆ gt4py ⊆ Python` needs three things: gt4py accepts every
PurePy program, gives it the same meaning, and itself keeps Python's
behaviour. A superset may accept more, so the "excluded by design" gaps are
not obstacles. Two kinds of gap are:

- **PurePy constructs gt4py rejects.** Some need only frontend work: `and`/`or`,
  `assert`, `match` on tuples and dataclasses, lambdas and nested `def`s
  (inlined), declare-then-assign, module-qualified calls, generics by
  monomorphisation, unions joined across branches. Others are hard for stencil
  and GPU backends: lists and dictionaries of unknown length, strings,
  recursion on runtime data, recursive datatypes, unbounded `int`, `print`,
  `sys.argv`, `sys.exit`.
- **Meaning.** The rows of the previous table.

PurePy is also still growing: slicing, sets, exceptions, classes with methods
and decorators are listed as omitted from v0.27. A superset would hold only
for a pinned version. Three designs were considered:

1. **Superset of a PurePy profile.** Pin a version, define a scalar core, and
   make gt4py accept it with Python's meaning. This is a subset relation with
   PurePy, not a superset, and leads to the shared core below.
2. **Evaluate the rest of PurePy at compile time.** gt4py accepts all of
   PurePy, but everything outside the core must be computable from captured
   constants and static arguments. PurePy's purity and static name resolution
   make this sound. It is the closest to the full chain.
3. **Runtime support for all of PurePy.** Needs heap data, recursion and
   unbounded integers in generated stencil code. Not realistic.

## A shared core

The safer target is the set of definitions both languages accept with the same
meaning. It shrinks rather than breaks when the two disagree, because only code
that passes both type checkers belongs to it.

### What it contains today

- **Types:** scalar `float`, `int`, `bool`, fixed tuples, and data-only
  dataclasses defined at module level without field defaults.
- **Functions:** plain `def` with every parameter and the return type
  annotated; ordinary parameters only.
- **Statements:** locals declared and assigned once as `x: float = e`;
  `if`/`elif`/`else` in which every branch returns.
- **Expressions:** `+ - * /` on operands of identical type, comparisons, `not`,
  conditional expressions, tuple indexing by literal, dataclass construction
  and field access, calls to other core functions.
- **Literals:** `float` literals only, because of the `int64`/`int32` mismatch.

Missing from both sides, hence from the core: a way to combine conditions,
mathematical functions, and dtype conversions.

### Two structural problems

1. **Core functions cannot call each other in gt4py.** PurePy forbids
   decorators, so core functions are plain `def`s; gt4py only calls decorated
   operators.
2. **gt4py cannot apply a scalar function to fields.** Field-operator
   parameters do not promote a scalar parameter to a field argument; only scan
   bodies take scalar recurrences. The core would be usable in scan bodies and
   nowhere else.

### Changes that would make it useful

All are on the gt4py side. They are the extensions E1–E6 of the work plan.

1. `and` and `or` on scalar `bool`.
2. Bare declarations with definite-assignment checking.
3. Literals that take the dtype their context needs.
4. Plain core functions as callees.
5. Elementwise lifting of core functions over fields.
6. A written rule for each row of the "different meaning" table that can
   diverge silently: either Python's behaviour, or undefined in PurePy's sense.

PurePy's `int <: float` rule stays outside the core: mixed code is a gt4py type
error and never enters the shared subset.

## What gt4py can take from PurePy's method

- **Two-axis conformance suite.** Each test's directory names the outcome
  under Python and the outcome under PurePy, for example
  `python-raises/typing-rejects/`.
- **Attributed rejections.** The first line of a rejected test names the
  judgement and rule at which it must fail, for example
  `# judgement: synth, rule: call`.
- **Exclusion tables.** "Excluded by design" against "omitted from this
  version" is the same distinction as the snapshot's "frontend rejection"
  against "backend limitation".
- **Definite assignment.** PurePy's context entries (definitely assigned,
  definitely unassigned, possibly unassigned) make precise what the snapshot
  describes as a name being available after a branch "when the SSA analysis can
  establish it".

## Sources

- PurePy landing page: <https://purepy-org.github.io/>
- PurePy Language Specification v0.27.9, chapters 1–3 and annex B
- [[personal/egparedes/next-dsl-documentation/next-dsl-documentation_specification|gt4py.next specification snapshot]], sections 1–8
