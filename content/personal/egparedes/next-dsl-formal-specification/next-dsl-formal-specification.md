---
title: "A formal gt4py.next DSL specification with a PurePy-compatible core and derived conformance suites: work plan"
author: egparedes
tags: [documentation, dsl, specification, formal-semantics, purepy, conformance, test-suite, frontend, type-system, field-operators, scan, validation, prior-art]
created: 2026-12-07
status: draft
---

> **TL;DR** Write a normative specification of the `gt4py.next` DSL using the
> method of the [PurePy](https://purepy-org.github.io/) specification (abstract
> grammar, named typing rules, operational semantics, explicit exclusion
> tables), extend the DSL slightly so that a scalar core agrees exactly with
> PurePy, and derive two test suites from the specification: one that decides
> whether a Python function definition is a valid operator of a given kind, and
> one that checks whether a parser or interpreter accepts and rejects the right
> constructs. This note is the work plan; it contains no specification text yet.

## Problem / motivation

The [[personal/egparedes/next-dsl-documentation/next-dsl-documentation|DSL documentation snapshot]]
describes what `gt4py.next` does at one revision and records 22 places (C1–C22)
where sources or execution modes disagree. It is descriptive: it cannot say
which behaviour is right, and its probes were not kept, so it cannot be re-run.
That snapshot anticipates a later normative specification; this plan is that
follow-up.

PurePy is a formally specified, mutation-free subset of Python for scientific
computing, with a public conformance suite of 896 tests and a public reference
implementation. Comparing it
with the snapshot showed that the two languages share a philosophy (purity,
mandatory annotations, Boolean-only tests, no loops) but almost no usable
syntax, and that a few small changes on the gt4py side would give them a common
scalar core. A core with an external formal semantics is useful for scalar
physics kernels, and it gives the gt4py specification a fixed point to build on.

Three things are missing today:

- a single normative answer to "is this function a valid field operator, scan
  operator or program?";
- tests that tie each acceptance and each rejection to a named rule;
- a defined meaning for the numerical and Boolean cases that differ between
  Python, embedded execution and compiled backends (C6, C14).

## Background: the PurePy comparison in brief

The full comparison is in the
[[personal/egparedes/next-dsl-formal-specification/next-dsl-formal-specification_purepy-compatibility|compatibility appendix]].
It used PurePy v0.27.9 and the snapshot's rules for gt4py at `f3b3ab28`. The
gt4py statements were then probed on embedded execution and `itir_python`, and
the PurePy statements with the reference implementation at v0.27.12; the
[[personal/egparedes/next-dsl-formal-specification/next-dsl-formal-specification_probes|probe record]]
lists what was confirmed and corrected, and the points below reflect it:

- **PurePy guarantees.** Every valid PurePy program is valid Python with the
  same runtime behaviour, and is well typed under mypy. gt4py makes neither
  promise.
- **Shared core today.** Annotated functions over scalar `float`, `int`, `bool`,
  fixed tuples and data-only dataclasses; single-assignment locals declared as
  `x: T = e`; `if`/`else` where every branch returns; arithmetic on operands of
  identical type; comparisons, `not`, conditional expressions.
- **What keeps the core from being usable.**
  - No shared way to combine conditions: PurePy has no `& | ~`, gt4py rejects
    `and`/`or`.
  - No shared way to bind a value in a branch: PurePy needs a bare declaration
    `x: T`, which gt4py cannot parse.
  - Integer literals: with `x: int` (`int64` in gt4py), `x + 1` is rejected
    because `1` is typed `int32`.
    The same happens when a Python `3` is passed for an `int` parameter on
    `itir_python`.
  - Core functions cannot call each other reliably: PurePy forbids decorators.
    gt4py's frontend accepts an undecorated callee and embedded execution runs
    it, but lowering for `itir_python` crashes.
  - A scalar function cannot be applied to fields inside a field operator.
    Called from Python, embedded execution lifts it by accident and
    `itir_python` crashes.
- **Differences inside the core that raise no error.** Integer overflow wraps,
  integer `/` has an integer static type but computes a float that is truncated
  on write, integer `//` by zero gives `0`, and floating-point
  operations may be reordered. `//` and `%` on negative operands match Python
  on embedded and `itir_python`. On gtfn integer `/` truncates, `//` does not
  compile and `%` takes the sign of the dividend.

## Proposal

### Deliverables

| # | Deliverable | Purpose |
|---|---|---|
| D1 | Normative specification | Grammar, well-formedness rules, operational semantics, exclusion tables, per kind |
| D2 | Reference checker | Small Python implementation of the well-formedness rules; answers "is this definition valid for kind X, and if not, which rule fails" |
| D3 | Definition-validity suite | Test corpus of function definitions per kind, each with the expected verdict and the responsible rule |
| D4 | Implementation-conformance suite | The same corpus plus generated per-primitive tests and value tests, run against parsers and interpreters through adapters |
| D5 | Runner and consistency tooling | Runs D3/D4 against any implementation, and checks that specification and suites stay in step |

Mechanisation in a proof assistant is not planned. The specification is written
so that it could be mechanised later (named rules, no prose-only rules).

### Kinds of definition

The specification assigns every definition to one of four kinds. Plain core
functions are a new kind; the other three exist today.

| Kind | Written as | Role |
|---|---|---|
| `core` | Plain `def`, no decorator | Scalar function valid in both PurePy and gt4py; callable from the other kinds |
| `field_operator` | `@field_operator` | Pure composition of operations on fields and scalars |
| `scan_operator` | `@scan_operator(axis, forward, init)` | Scalar recurrence lifted over a vertical axis |
| `program` | `@program` | Ordered sequence of output-writing operator calls |

### Extensions to gt4py that the specification assumes

Each is tagged `proposed` in the specification and in the tests until gt4py
implements it.

| # | Extension | Effect |
|---|---|---|
| E1 | `and` / `or` on scalar `bool` | The core gets Boolean connectives |
| E2 | Bare declaration `x: T` followed by one assignment per path, with definite-assignment checking | Branches can produce values; SSA rebinding stays legal outside the core |
| E3 | Integer and float literals, Python numbers passed as arguments, and captured module-level constants take the dtype their context or annotation requires; without a context an integer literal is `int64` and a float literal is `float64` | `x + 1` is valid for any integer or float `x`; `f(3)` is valid for an `int` parameter |
| E4 | Plain functions that pass the `core` check are valid callees on every execution path | Core functions compose without decorators; today only the frontend and embedded execution accept them |
| E5 | Elementwise lifting of `core` functions over fields, identical on every execution path | The core is usable in field operators, not only scan bodies; today embedded execution lifts by accident |
| E6 | A written rule for each numerical edge case: either Python's behaviour, or "undefined" in PurePy's sense | The core has one meaning everywhere |

PurePy's `int <: float` rule is deliberately left out of the core: mixed
int/float code stays a gt4py type error, so it never enters the shared subset.

### Decisions taken

Decided by the author on 2026-12-07 and 2026-12-08; not yet reviewed by the
team.

- **Guiding rule.** Embedded execution follows Python and, where it says
  something, the Python array API standard. This is read as: whatever gt4py
  accepts gives the value Python and the array API give; gt4py may reject more
  than they do. The no-implicit-promotion rule therefore stays.
- **Literals (E3).** A literal or a Python number takes the dtype of the operand
  or parameter it meets, as the array API specifies for Python scalars and as
  NumPy 2 does. Details:
  - with no context, `int64` and `float64`, replacing today's
    `int32`-if-it-fits rule;
  - an integer literal outside the range of its target dtype is an error;
  - an integer literal in a float context must be exactly representable
    (|n| <= 2**53). This replaces an earlier "rounded, as in Python": Python
    compares an `int` with a `float` exactly, so `2.0**53 < 2**53 + 1` is true
    in Python and false once the literal is a `float64`;
  - in the core only, an integer literal becomes a float just as a direct
    operand of an arithmetic or comparison operator. Bound or returned as a
    `float`, Python keeps the `int` and prints `1`, not `1.0`;
  - a float literal with an integer operand is rejected.
- **Integer `/`.** The result is `float64` for every integer operand type, as in
  Python and NumPy. Writing it to an integer field is then a type error, and
  users write `//` or a cast. Truncating division is ruled out. gtfn truncates
  today (probe D1c) and has to change.
- **Floating point (E6).** The specification defines each of `+ - * /` as one
  IEEE 754 operation in source order. Embedded execution and `itir_python` are
  tested bit-exactly. Compiled backends are tested within a per-test tolerance,
  and math functions are specified up to a stated error. Tolerance is a test
  policy, not part of the semantics.
- **`if` and `match`.** Scalar-only for now: the test is a scalar `bool` and one
  branch runs. Conditions over domains need syntax of their own.
- **Unannotated literals.** A name bound to a bare literal, as in `y = 1`,
  keeps a weak type until its first use fixes the dtype, and falls back to
  `int64` or `float64` if nothing does. This is the migration path from the
  `int32`-if-it-fits rule: `y = 1; y + some_int32` keeps working.
- **Branches in lifted core functions (E5).** A backend may evaluate both
  branches of an `if`, `and`, `or` or conditional expression when the function
  is lifted over fields, but the unselected branch must not change the result.
  This relies on the next decision: no defined operation raises.
- **Overflow and division by zero (E6).** In the core they are undefined in
  PurePy's sense, because Python raises or has unbounded integers where arrays
  do not. In the field layer float division by zero follows IEEE 754 (`inf`,
  `nan`). Integer overflow, and integer `//` and `%` by zero, are undefined in
  the field layer too.
- **`//` and `%`.** Python's floor rule: the result of `%` takes the sign of the
  divisor. gtfn does not conform today (`//` does not compile, `%` follows
  C++).
- **C2, default domains of multiple outputs.** Each output is written on its own
  domain. Embedded execution, which intersects them, has to change.
- **C5, `**`.** Same typing as `power`: matching dtypes and normal dimension
  promotion. `float_field ** 2` stays valid through E3. Integer `**` with a
  negative exponent is undefined (`ValueError` on two paths, `0` on gtfn).
- **C6, negation.** `not` applies to scalar `bool` only. `~` applies to bool
  fields and to gt4py bool scalars; a Python `bool` argument is converted
  before the operator sees it, so `~True` is never Python's `-2`.
- **C9, reductions.** Typed identities: zero for sum, `-inf`/`+inf` for
  floating `max_over`/`min_over`, the integer extrema for integer ones. A sum
  keeps its input dtype. NaN propagates.
- **C14, remaining cases.** `maximum` and `minimum` propagate NaN, as the array
  API specifies. Everything else in C14 is covered by the decisions above.
- **C18, aliasing.** A program call has snapshot semantics: the right-hand side
  reads the values from before the call. An output that aliases an input read
  through a shift is rejected until backends implement this.
- **Format and home.** Markdown, with the grammar, operator, builtin and dtype
  tables in one machine-readable source. Drafts stay in this repository until
  phase 1 is done, then move to the gt4py repository with the suites.

### Specification structure and method

The method is PurePy's; the content beyond the core is gt4py's own.

1. **Conformance.** Verdict protocol (below), the meaning of `current` and
   `proposed`, the pinned PurePy version, the pinned gt4py baseline.
2. **Syntax.** One abstract grammar, with the productions each kind admits.
3. **Well-formedness.** Types (dtypes, dimensions, fields, products, named
   collections, callables), then judgements with named rules for expressions,
   statements, definitions of each kind, and calls between kinds.
4. **Operational semantics.** For the core, PurePy's semantics restricted to the
   core, cited by rule name rather than restated. For fields, the pointwise,
   remapping, reduction, scan and program-write rules of the snapshot, made
   precise.
5. **Annexes.** "Excluded by design", "Omitted from this version", and the
   resolved conflict register.

Conventions:

- Every rule has a stable identifier, used by tests and by checker diagnostics.
- Every rule and table row carries a status: `current` (holds at the baseline)
  or `proposed` (an extension or a resolved conflict gt4py does not implement).
- Operator, builtin and dtype tables are kept in one machine-readable source
  that the specification text, the reference checker and the test generator all
  read.
- The core chapter is written as a difference against PurePy: which PurePy rules
  apply unchanged, which are restricted, and why.
- Each C1–C22 entry gets a normative resolution. The snapshot's
  "Interpretation" is adopted unless "Decisions taken" says otherwise.

### Verdict protocol

A test expects exactly one of five verdicts. An implementation reports its
outcome through an adapter. The exit statuses 0, 1, 3, 4 and 5 have the meaning
they have in PurePy's runner, so that tooling can be shared.

| Expected verdict | Meaning | Exit status |
|---|---|---|
| `accept` | Valid for the stated kind | 0 |
| `reject-syntax` | Outside the grammar of the kind | 1 |
| `reject-type` | Inside the grammar but ill-formed | 3 |
| `undefined` | Well-formed, but execution reaches an operation the specification leaves undefined | 4 |
| `omitted` | Uses a feature listed under "Omitted from this version" | 5 |

An implementation can also report two outcomes that no test expects. Both are
failures unless the test is on that implementation's expected-failures list.

| Reported outcome | Meaning | Exit status |
|---|---|---|
| `unsupported` | Valid, but the implementation declares it does not support it | 8 |
| `crash` | Any other failure, for example `AssertionError`, `NameError` or `NotImplementedError` | other |

These statuses apply to the check step. When a well-formed test is then run,
the run is compared by its outcome (printed output, or the exception raised),
since a program that raises also exits with status 1. Statuses 6 and 7 are left
free because the `purepy` implementation uses them for "stuck" and "fuel
exhausted". A crash never counts as a rejection. The snapshot records several inputs that
gt4py turns away only by crashing (chained assignment, names in local
annotations, same-named captures); under this protocol those are failures.

### Test format

A test is one Python module containing undecorated definitions and a comment
header. The harness applies the decorator for the stated kind, so the same file
can be given to any parser, not only gt4py's.

```python
# entry: f
# kinds: f=field_operator
# expect: reject-type
# judgement: synth, rule: binop-dtype
# status: current
from gt4py_conformance.env import I, Field, Dims, float64, int64

def f(a: Field[Dims[I], float64], b: Field[Dims[I], int64]) -> Field[Dims[I], float64]:
    return a + b
```

- `entry` names the definition under test. `kinds` gives the kind of each
  definition in the module, so that a program can call an operator and an
  operator can call a helper; a definition not listed is `core`. A scan operator
  also states its decorator arguments, for example
  `# scan: s(axis=K, forward=True, init=0.0)`, because they affect validity.
- Non-core tests import from a fixed test environment defined by the
  specification: a set of dimensions, offsets, connectivities and collection
  types.
- `core` tests import nothing outside PurePy's predefined modules and are valid
  PurePy modules. Value tests print results at module level, as PurePy's do, so
  plain Python, mypy and a PurePy implementation can run them unchanged. Each is
  checked in a directory of its own, because `purepy --check` checks every
  module beside the one it is given. How a gt4py
  backend executes such a module is a phase-1 design item: today a scalar
  function only runs as a scan body, and lifting (E5) is still `proposed`.
- Known deviations of an implementation live in a per-implementation
  expected-failures list with a reason, not in the test.
- `core` tests carry a second verdict, `# purepy:`, when PurePy's differs from
  the core's, because the core rejects some programs that PurePy accepts. The
  [[personal/egparedes/next-dsl-formal-specification/next-dsl-formal-specification_core|core chapter]]
  describes the format as implemented.

### The two suites and their oracles

The header written by a person is the ground truth. The reference checker is
itself tested against the headers; it is never the source of an expected
verdict for a hand-written test.

**D3, definition validity.** Question: is this definition a valid operator of
kind X? Organised by kind and rule. Hand-written. Requirements enforced by
tooling:

- every rule has at least one accepting and one rejecting test;
- the rule named in a rejecting test is the rule at which the reference checker
  fails;
- the reference checker also accepts live function objects, so it works as a
  user-facing validation tool and not only on test files.

**D4, implementation conformance.** Question: does this parser or interpreter
accept every valid primitive and reject every invalid one, and compute the
specified values? It contains D3 plus:

- generated tests expanding the operator, builtin and dtype tables (every
  operator with every operand-type combination), with verdicts computed from the
  tables;
- generated mutation tests for the rejected-construct catalogue (one excluded
  Python construct inserted into a valid definition);
- value tests, first for the core only, with the recorded outcome of plain
  Python as the expected result.

Generated tests share a source with the checker, so they only show that an
implementation matches the tables. The tables are reviewed by hand, and every
table row also has at least one hand-written test.

Adapters planned: plain Python, mypy, the `purepy` reference implementation
(core only), the reference checker, the gt4py frontend, and the embedded,
`itir_python` and gtfn execution paths.

### Phases

Status on 2026-12-08: phase 1 is drafted in the
[[personal/egparedes/next-dsl-formal-specification/next-dsl-formal-specification_core|core chapter]],
with the reference checker, 210 tests and five adapters under `conformance/`.
Phase 0 is done for embedded execution, `itir_python`, gtfn and PurePy; see the
[[personal/egparedes/next-dsl-formal-specification/next-dsl-formal-specification_probes|probe record]].
The phase-0 decisions are listed under "Decisions taken"; they await team
review.

| Phase | Work | Deliverable | Exit criterion |
|---|---|---|---|
| 0. Baseline | Pin a gt4py commit and a PurePy version; diff PurePy v0.27.9 against the current v0.27.12; re-run every snapshot claim this plan relies on as a kept, replayable probe; look for a runnable PurePy implementation; settle the open questions marked "phase 0" | Probe scripts with logs; list of confirmed and corrected claims; decisions recorded | Every `current` claim used by phase 1 is backed by a probe; extension list E1–E6 confirmed or revised |
| 1. Scalar core, end to end | Grammar, typing and semantics for kind `core` as a difference against PurePy; reference checker for `core`; hand-written tests; runner with the Python, mypy, `purepy`, checker and gt4py-frontend adapters | Core chapter, checker, core tests, runner | Rule coverage holds; checker agrees with every header including attribution; all accepting core tests pass under Python, mypy and `purepy`; the checker accepts nothing from PurePy's suite that PurePy rejects; gt4py accepts every `current` accepted test and no `proposed` one, and every crash is a listed expected failure. gt4py is not asked to reject what the core rejects, and `undefined` tests are only declared |
| 2. Field operators, pointwise | Dtypes, dimensions, field and product types, promotion, operators and builtins, `where`, `broadcast`, `astype`, binding and control flow, calls into the core (E4), lifting (E5); table generator | Chapters, checker support, D3 tests for `field_operator`, generated table tests | As phase 1 for the new rules; generated and hand-written verdicts agree on every table row |
| 3. Remapping, reductions, scans, programs | Shifts, connectivities, neighbor reductions, `concat_where` (marked experimental), `scan_operator`, `program`, domains and `out` | Remaining chapters; D3 tests for `scan_operator` and `program` | Rule coverage for all four kinds; every C1–C22 entry has a resolution or an owner |
| 4. Values | Core value tests run on embedded, `itir_python` and gtfn through adapters; the E6 rules exercised. Optional extension, to be decided then: value tests for pointwise field operations | D4 value tests and backend adapters | Each E6 case has a test per backend, with a pass or a listed expected failure |
| 5. Adoption | Consistency checks in CI (rule coverage, attribution, table agreement); a gt4py ADR; move from this repository to its permanent home | CI jobs, ADR | Suites run in gt4py CI; the specification has an owner |

Implementing E1–E5 in gt4py is separate work, tracked through the `proposed`
tests turning from expected failures into passes.

### Where things live

The plan and early drafts stay in this
repository; the suites, runner and reference checker go to the gt4py repository
as a separately installable package, following `purepy-conformance`; the
specification is published with the gt4py documentation.

## Alternatives considered

- **Keep extending the descriptive snapshot.** It cannot resolve conflicts or
  define the extensions, and it produces no tests.
- **Make gt4py a superset of PurePy.** Not feasible for stencil backends:
  PurePy has lists and dictionaries of unknown length, strings, unbounded
  integers and recursion on runtime data, and it is still growing.
- **Generate the whole suite from a machine-readable specification.** Systematic,
  but the expected verdicts would come from the encoding under test, and
  context-dependent rules (definite assignment, capture, scan typing) do not
  enumerate usefully. Generation is kept for the tables only.
- **Mechanise the specification, as PurePy does in Isabelle/HOL.** Deferred; the
  cost is high and the reference checker gives most of the practical benefit.
- **Use gt4py's own test tree as the conformance suite.** Its tests are tied to
  gt4py's API and backend matrix and do not attribute rejections to rules.

## Open questions / conflicts

Still open:

1. **Team review of the decisions above.** They are the author's. Those that
   change accepted programs or computed values need agreement before gt4py
   implements them: the literal default, the `float64` result of integer `/`,
   `**` typed as `power`, per-output default domains, and the gtfn changes for
   `/`, `//` and `%`.
2. **Running core value tests on gt4py backends.** Which wrapping the harness
   uses before E5 exists: a scan body over a one-level column, or something
   else. A phase-1 design item.
3. **Coordination with PurePy.** Whether its authors would define an extension
   mechanism, which would let the field layer be stated as an extension of
   PurePy rather than beside it.
4. **Unprobed backends.** DaCe, GPU and JAX.

Resolved since the first version of this plan: a public `purepy` checker and
interpreter exists and passes its own conformance suite here, so the PurePy
side of the core tests runs against it; the specification pins PurePy v0.27.12.

Overlaps and conflicts with existing proposals:

- [[personal/egparedes/next-dsl-documentation/next-dsl-documentation|DSL documentation snapshot]]:
  this plan is its normative follow-up and uses C1–C22 as input. The snapshot
  stays the evidence record; phase 0 replaces its unretained probes.
- [[personal/havogt/closure-variable-resolution|Closure variable resolution]]:
  overlaps E4 and the specification's name-resolution rules. That proposal
  resolves references by value at decoration time; the specification should
  state the same model. E4 adds a case its summary does not mention, a plain
  function as a callee.
- [[personal/havogt/dtype-generic-fields/dtype-generic-fields|Dtype-generic fields]]:
  interacts with E3 (a literal adapting to a generic dtype) and E5 (lifting
  could reuse its specialisation machinery). Its value-constrained `TypeVar`s
  are outside the core, because PurePy omits bounds and constraints on type
  parameters.
- [[personal/havogt/boundary-condition-syntax/boundary-condition-syntax|Boundary-condition syntax]]:
  conflict. It explores `if`/`elif`/`else` and `match` over domain conditions as
  sugar for `concat_where`. This plan fixes `if` to a scalar `bool` test, as
  PurePy does, and `match` is PurePy syntax with PurePy's meaning. The decision
  here is scalar-only for now, which is compatible with that proposal's first
  steps (`cases(...)`, `concat[...]`, `with concatenated()`) and conflicts only
  with its `if`/`elif`/`else` and `match` forms.
- [[personal/havogt/scan-redesign/scan-redesign|Scan redesign]] and
  [[personal/tehrengruber/scan-design/scan-design|Redesign of the vertical scan]]:
  the specification formalises the current scalar-recurrence `scan_operator`. A
  redesign replaces that chapter and its tests; the scan rules are kept separate
  from the core so that they can be swapped.
- [[personal/egparedes/connectivities-as-types/connectivities-as-types|Connectivities as types]]:
  the specification formalises today's `Field[Dims[...], dtype]` annotations,
  which mypy rejects. That proposal would change the type-expression grammar and
  could make field-operator signatures well typed under mypy, which is PurePy's
  standard.
