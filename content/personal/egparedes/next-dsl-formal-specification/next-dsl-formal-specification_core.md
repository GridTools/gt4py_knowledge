---
title: "gt4py.next DSL specification, kind core: the scalar subset shared with PurePy"
author: egparedes
tags: [documentation, dsl, specification, formal-semantics, purepy, conformance, test-suite, frontend, type-system, validation]
created: 2026-12-08
status: draft
---

> **Context.** Appendix to
> [[personal/egparedes/next-dsl-formal-specification/next-dsl-formal-specification|the formal-specification work plan]];
> it is the phase-1 deliverable of that plan. It specifies one of the four kinds
> of definition, `core`: plain scalar functions that are valid in both
> [PurePy](https://purepy-org.github.io/) and gt4py. The chapter is normative
> for that kind. The other three kinds (`field_operator`, `scan_operator`,
> `program`) are not specified yet.

## 1. Scope and conformance

### 1.1 What is specified

A **core module** is a Python module made of dataclass definitions, annotated
constants and function definitions, written in the grammar of section 2 and
well-formed by the rules of section 3. A **core function** is a function
definition of a core module. Section 4 gives a core module its meaning.

This chapter is written as a difference against the PurePy specification,
version 0.27.12. Rules that PurePy already has keep PurePy's names and are not
restated in full; the chapter says how each is restricted. The gt4py baseline is
commit `f3b3ab28ecfc4de6ef914d6e7bed17a5447fd43f`.

### 1.2 Relation to PurePy

Three properties tie the core to PurePy. The test suite checks all three.

1. **Soundness.** Every well-formed core module is a well-formed PurePy program
   and a mypy-clean Python program. Where its execution is defined (section 4),
   Python, PurePy and gt4py give the same result.
2. **Shared rejections.** The rules of section 3.5 and the constructs of
   annexes 5.1 and 5.3 are PurePy's: a module rejected through one of them is
   rejected by PurePy. For a module with a single defect the verdict is
   PurePy's, and for an ill-formed one the rule is too. A module with several
   defects can get different verdicts, because the two checkers need not meet
   the defects in the same order.
3. **Restrictions.** Where PurePy accepts a program and the core does not, the
   verdict is `omitted` if a gt4py extension could admit the construct later,
   and `reject-syntax` or `reject-type` otherwise, depending on whether the
   grammar or a typing rule excludes it.

### 1.3 Verdicts

The verdicts are those of the plan's verdict protocol. `accept`,
`reject-syntax`, `reject-type` and `omitted` are decided by checking a module.
`undefined` is a property of one execution: the module is well-formed, and the
execution reaches an operation that section 4 leaves undefined.

### 1.4 Status of a rule or test

`current` means that the gt4py baseline frontend accepts the construct when the
function is decorated as a field operator. It says nothing about computed
values: no core value has been checked on a gt4py backend yet. `proposed` means
that gt4py needs an extension or a decision of the plan first; the test names
which.

## 2. Syntax

```text
module      ::= [dataclass-import] item* scaffold*
dataclass-import ::= "from dataclasses import dataclass"
item        ::= class | constant | function
class       ::= "@dataclass" "class" NAME ":" field+
field       ::= NAME ":" type
constant    ::= NAME ":" type "=" expr
function    ::= "def" NAME "(" [param ("," param)*] ")" "->" type ":" body
param       ::= NAME ":" type
body        ::= [DOCSTRING] stmt+

stmt        ::= NAME ":" type                    -- declaration
              | NAME ":" type "=" expr           -- declaration with assignment
              | NAME "=" expr                    -- assignment
              | "return" expr
              | "if" expr ":" stmt+ ("elif" expr ":" stmt+)* ["else" ":" stmt+]
              | "pass"

expr        ::= NAME | literal
              | unop expr | expr binop expr | expr compare expr
              | expr "and" expr | expr "or" expr
              | expr "if" expr "else" expr
              | "(" expr ("," expr)* [","] ")"   -- tuple, one or more components
              | expr "[" int-literal "]"
              | expr "." NAME
              | NAME "(" [argument ("," argument)*] ")"
argument    ::= expr | NAME "=" expr             -- keywords in constructor calls only
literal     ::= "True" | "False" | INTEGER | FLOAT
int-literal ::= ["-" | "+"] INTEGER
unop        ::= "not" | "-" | "+"
binop       ::= "+" | "-" | "*" | "/" | "//" | "%" | "**"
compare     ::= "<" | "<=" | ">" | ">=" | "==" | "!="

type        ::= "bool" | "int" | "float" | NAME
              | "tuple" "[" type ("," type)* "]"

scaffold    ::= "print" "(" expr ")"
```

Operator precedence and associativity are Python's. A comparison has exactly two
operands. The identifiers `_`, `match`, `case` and `type` are not names.

The `scaffold` production exists for tests only: a test module prints the
results of calling its functions, so that Python, PurePy and a gt4py backend can
be compared by their output. Scaffold lines are typed by the rules of section 3
but are not part of any core function.

## 3. Well-formedness

### 3.1 Types

The types are `bool`, `int`, `float`, `tuple[T1, ..., Tn]` with n >= 1, and the
dataclasses of the module. `int` is the 64-bit signed integer type and `float`
is IEEE 754 binary64; in gt4py they are `int64` and `float64`.

There is no subtyping. In particular `int` is not a subtype of `float`, which is
the main restriction against PurePy, and `bool` is not a subtype of `int`, as in
PurePy. Two types are the same when they are structurally equal.

### 3.2 Operators

<!-- generated: operators -->
| Operators | Operand types | Result | Status |
|---|---|---|---|
| `+`, `-`, `*`, `//` | `int`, `int` | `int` | current |
| `+`, `-`, `*`, `/`, `//` | `float`, `float` | `float` | current |
| `%` | `int`, `int` | `int` | current |
| `/` | `int`, `int` | `float` | proposed |
| `<`, `<=`, `>`, `>=`, `==`, `!=` | `int`, `int` | `bool` | current |
| `<`, `<=`, `>`, `>=`, `==`, `!=` | `float`, `float` | `bool` | current |
| unary `not` | `bool` | `bool` | current |
| unary `-`, `+` | `int` | `int` | current |
| unary `-`, `+` | `float` | `float` | current |
<!-- /generated -->

`**` is not in the table because its typing depends on the exponent being a
literal; see rule `binop` and rule `core-pow`.

### 3.3 Literals

`True` and `False` have type `bool`, and a float literal has type `float`. An
integer literal, with its optional sign, has type `int` and must lie in the
`int64` range.

One conversion exists (rule `core-literal`). An integer literal that is a direct
operand of an arithmetic or comparison operator whose other operand has type
`float` denotes the `float` of equal value, and must satisfy |n| <= 2**53. So
`x + 1`, `2 * x` and `x < 0` are well-formed for `x: float`.

The conversion is this narrow for two reasons, both about agreeing with Python:

- Python keeps an `int` where PurePy's subtyping allows one in a `float`
  position. `y: float = 1` followed by `return y` returns the integer `1`, and
  prints `1`, not `1.0`. So binding, returning or passing an integer literal
  where a `float` is required is ill-formed (rule `core-no-promotion`).
- Python compares an `int` with a `float` exactly, without rounding the `int`.
  `2.0**53 < 2**53 + 1` is true in Python and false once the literal is a
  `float64`. The bound 2**53 excludes the literals for which the two differ.

### 3.4 Names, scope and assignment

Module-level names are bound in order: a constant, a dataclass or a function can
be used only below its definition. For constants and dataclasses this is
PurePy's rule; for functions PurePy allows forward references and recursion and
the core does not (rule `core-order`), because gt4py resolves a callee when the
caller is defined.

Inside a function, the rules are PurePy's:

- Every local is declared once with its type. Parameters and locals of one
  function have pairwise distinct names, counted over the whole body.
- A variable is assigned at most once on every path. `x = e` requires `x`
  declared, in scope and not possibly assigned.
- A variable is read only where it is definitely assigned.
- A variable declared inside a branch is in scope only in that branch.
- A local is local in the whole function, as in Python: before its
  declaration the name is unbound, even if the module binds the same name.
- Every path through a function ends in a `return`, and nothing follows a
  statement that always returns.

A local may have the name of a module-level function or constant, which it then
hides. No name rebinds a predefined name (rule `core-reserved-name`).

### 3.5 Rules shared with PurePy

Each rule below is the PurePy rule of the same name, restricted to core types
and without subtyping. A rejection by one of these rules is also a rejection by
PurePy, attributed to the same rule.

<!-- generated: rules-purepy -->
| Rule | Judgement | Statement |
|---|---|---|
| `var` | synth | A name has the type of its binding. A local must be definitely assigned and in scope; a module-level constant or dataclass must be bound earlier in the module. |
| `binop` | synth | A binary operator or comparison has the result type of its entry in the operator table at the operand types. `**` takes a float base and an integer-literal exponent, or an int base and a non-negative integer-literal exponent, and has the type of the base. |
| `unop` | synth | A unary operator has the result type of its entry in the operator table. |
| `and` | synth | `a and b` has type `bool` when both operands have type `bool`. Evaluation is short-circuit. |
| `or` | synth | `a or b` has type `bool` when both operands have type `bool`. Evaluation is short-circuit. |
| `cond` | synth | `a if c else b` requires `c` of type `bool` and both branches of the same type, which is the type of the expression. Only the selected branch is evaluated. |
| `call` | synth | A call `f(e1, ..., en)` of a function defined earlier in the module takes exactly its positional parameters; each argument has the type of its parameter and the call has the return type. Keyword arguments are not allowed. |
| `constr` | synth | A constructor call `C(...)` of a dataclass defined earlier gives each field exactly once, positionally in field order or by keyword, at the type of the field. |
| `attr-object` | synth | `e.x` has the type of field `x` when `e` has a dataclass type with that field. |
| `tuple` | synth | `(e1, ..., en)` with n >= 1 has type `tuple[T1, ..., Tn]`. |
| `subscript-tuple` | synth | `e[k]` with `e` of type `tuple[T1, ..., Tn]` and `k` an integer literal, 0 <= k < n, has type T(k+1). |
| `subscript-tuple-neg` | synth | `e[-k]` with `e` of type `tuple[T1, ..., Tn]` and `k` an integer literal, 1 <= k <= n, has type T(n-k+1). |
| `declare` | stmt | `x: T` declares `x` at type `T` without assigning it. |
| `assign` | stmt | `x = e` requires `x` declared in scope and not possibly assigned, and `e` of the declared type. Each variable is assigned at most once on every path. |
| `declare-assign` | stmt | `x: T = e` declares `x` and assigns it; `e` has type `T`. |
| `return` | stmt | `return e` requires `e` of the declared return type. |
| `return-none` | stmt | A bare `return` is ill-formed, because no core function returns `None`. |
| `if` | stmt | `if c: s` requires `c` of type `bool`. A variable assigned in the branch is possibly assigned afterwards. |
| `if-else` | stmt | `if c: s else: s'` requires `c` of type `bool`. A variable is assigned afterwards when every branch that does not return assigns it. `elif` is a nested `if` in the `else` branch. |
| `seq` | stmt | Statements are checked in order. A statement after one that always returns is unreachable and ill-formed. |
| `def-body` | def-check | A function body returns on every path. Parameters and declared locals have pairwise distinct names, counted over the whole body including branches. |
| `class` | type-def | A `@dataclass` class with one or more annotated fields of core types, no defaults, bases, methods or type parameters, defines a product type. The module imports `dataclass` first. |
| `module` | module | The names bound at module level (dataclasses, constants and functions) are pairwise distinct. |
| `resolve-type` (unnamed in PurePy) | resolve-type | An annotation denotes `bool`, `int`, `float`, `tuple[T1, ..., Tn]` with n >= 1, or a dataclass defined earlier in the module. Any other name is not a type. |
| `synth-other` (unnamed in PurePy) | synth | Only tuples can be subscripted, and only dataclass values have fields. |
<!-- /generated -->

### 3.6 Rules the core adds

Each rule below rejects programs that PurePy accepts, except `core-first-order`,
whose violations PurePy also rejects by other rules.

<!-- generated: rules-core -->
| Rule | Judgement | Statement |
|---|---|---|
| `core-no-promotion` | synth | An `int` is never used where a `float` is required, and an operator never mixes `int` and `float` operands. The one exception is the literal rule (`core-literal`). |
| `core-literal` | synth | An integer literal lies in the `int64` range. As a direct operand of an arithmetic or comparison operator whose other operand is a `float`, it denotes the equal `float` and must satisfy \|n\| <= 2**53. |
| `core-pow` | synth | The exponent of `**` is an integer literal, non-negative when the base is an `int`. |
| `core-index-literal` | synth | A tuple index is an integer literal. |
| `core-order` | synth | A function is called only after its definition in the module. Recursion and forward references are therefore ill-formed. |
| `core-type` | resolve-type | PurePy types outside the core are not types: `None`, `str`, `object`, `list`, `dict`, `range`, `Callable`, `Literal`, `Never`, `Sized`, unions and the empty tuple. |
| `core-first-order` | synth | Functions and classes are not values: a function or class name occurs only as the callee of a call, and a callee is always such a name. |
| `core-scalar-operands` | synth | Operators apply to scalars only; tuples and dataclass values cannot be compared or concatenated. |
| `core-builtin` | synth | The PurePy builtins `len` and `range` are not available. |
| `core-single-module` | module | A core program is one module: it imports no module other than `dataclasses`. |
| `core-reserved-name` | module | A module-level name, parameter or local does not rebind a predefined name: `bool`, `int`, `float`, `tuple`, `dataclass`, `print`, or one of the PurePy builtins `str`, `object`, `list`, `dict`, `len`, `range`, `round`. |
<!-- /generated -->

## 4. Semantics

The meaning of a well-formed core module is the meaning PurePy's operational
semantics gives it, restricted to executions that satisfy the conditions below.
PurePy's semantics is Python's for these programs: strict left-to-right
evaluation, short-circuit `and`, `or` and conditional expressions, IEEE 754
binary64 floats, floor rounding for `//`, and a `%` result with the sign of the
divisor.

An execution is **defined** when both hold:

1. No operation raises in Python. This excludes division, floor division and
   modulo by zero, and a float `**` that overflows or raises `0.0` to a negative
   power.
2. Every value of type `int` that the execution computes lies in the `int64`
   range. PurePy's integers are unbounded; gt4py's are not.

Any other execution is **undefined**: an implementation may return any value or
fail. A float operation that overflows to an infinity or produces a NaN without
raising is defined, and its result is the IEEE 754 one.

For a defined execution, each of `+`, `-`, `*`, `/` on floats is one IEEE 754
operation, in source order. An implementation may not reorder or fuse them in
core code. This is the plan's floating-point decision; compiled backends are
tested within a tolerance, which is a test policy and not a relaxation of this
rule.

When a core function is lifted over fields by a field operator, a backend may
evaluate both branches of an `if`, `and`, `or` or conditional expression. That
is outside this chapter; it will be specified with kind `field_operator`.

## 5. Annex: constructs outside the core

Every construct that is not in the grammar of section 2 has an identifier, used
by tests and by the checker's diagnostics.

### 5.1 Rejected, as in PurePy

<!-- generated: syntax-rejected-shared -->
| Identifier | Construct |
|---|---|
| `python-syntax` | Not a syntactically valid Python module. |
| `def-unannotated` | A parameter or return type without an annotation. |
| `name-keyword` | The identifiers `_`, `match`, `case` and `type`. |
| `stmt-while` | `while` loops. |
| `stmt-for` | `for` loops. |
| `stmt-augassign` | Augmented assignment such as `x += 1`. |
| `stmt-global` | `global` and `nonlocal`. |
| `stmt-del` | `del`. |
| `stmt-mutation` | Assignment to an attribute or a subscript. |
| `expr-walrus` | Assignment expressions `(x := e)`. |
| `expr-is` | `is` and `is not`. |
| `expr-yield` | `yield`. |
| `import-position` | An import after another statement, or inside a function. |
| `import-star` | `from M import *`. |
<!-- /generated -->

### 5.2 Rejected by the core, valid PurePy

Excluded by design: these need values of unknown size, mutation, or functions
as values.

<!-- generated: syntax-rejected-core -->
| Identifier | Construct |
|---|---|
| `class-empty` | A dataclass without fields. |
| `stmt-nested-def` | A function defined inside a function. |
| `stmt-expr` | An expression statement other than a docstring as the first statement of a function. |
| `expr-lambda` | `lambda`. |
| `expr-comprehension` | List and dictionary comprehensions. |
| `expr-list` | List displays. |
| `expr-dict` | Dictionary displays. |
| `expr-str` | String literals outside a docstring. |
| `expr-none` | The literal `None`. |
| `expr-empty-tuple` | The empty tuple `()`. |
| `expr-in` | `in` and `not in`. |
| `module-item` | A module-level statement other than the dataclass import, a dataclass, an annotated constant, a function definition or a `print(e)` of the test scaffold. |
| `import` | An import of a PurePy predefined module other than `from dataclasses import dataclass`. |
<!-- /generated -->

### 5.3 Omitted from this version, as in PurePy

<!-- generated: syntax-omitted-shared -->
| Identifier | Construct |
|---|---|
| `decorator` | Decorators on functions. |
| `default-arg` | Default parameter values. |
| `param-kind` | `*args`, `**kwargs`, keyword-only and positional-only parameters. |
| `print` | `print` inside a function, as an expression, or with other than one positional argument. |
| `chained-comparison` | Chained comparisons `a < b < c`. |
| `bitwise-operator` | `&`, `^`, `~`, `<<`, `>>` and `@`. The operator `\|` is in the grammar and has no overload (rule `binop`). |
| `unpacking-assignment` | Unpacking assignment `a, b = t`. |
| `chained-assignment` | Chained assignment `a = b = e`. |
| `slicing` | Slices. |
| `starred` | Starred expressions and argument unpacking. |
| `fstring` | f-strings. |
| `literal-kind` | Complex, bytes and ellipsis literals. |
| `set` | Set displays and comprehensions. |
| `exceptions-effects` | `try`, `raise`, `with`, `async` and `await`. |
| `class-form` | Classes other than plain `@dataclass` classes at module level: other decorators, field defaults, methods, classes inside functions. |
| `import-library` | Imports of standard-library modules PurePy does not predefine, and relative imports. |
| `type-form` | String annotations and `tuple[T, ...]`. |
<!-- /generated -->

### 5.4 Omitted from this version, valid PurePy

A gt4py extension could admit these later.

<!-- generated: syntax-omitted-core -->
| Identifier | Construct |
|---|---|
| `match` | `match` statements. Valid PurePy; the gt4py baseline rejects them. |
| `assert` | `assert` statements. Valid PurePy; the gt4py baseline rejects them. |
| `generic` | Type parameters on functions and classes. |
| `class-extend` | Dataclass inheritance. |
<!-- /generated -->

The next four are found by typing, not by the grammar. The last one,
`attribute-builtin`, is omitted in PurePy too.

<!-- generated: omitted-typing -->
| Rule | Judgement | Statement |
|---|---|---|
| `bool-equality` | omitted | `==` and `!=` on `bool` operands. Valid PurePy; the gt4py baseline rejects it. |
| `float-modulo` | omitted | `%` on `float` operands. Valid PurePy; the gt4py baseline rejects it. |
| `round` | omitted | The builtin `round`. Valid PurePy; gt4py has no equivalent yet. |
| `attribute-builtin` | omitted | Attributes that Python defines on values that are not dataclass instances, such as `x.real`. |
<!-- /generated -->

## 6. Tools and tests

Everything is under `conformance/`, next to this note.

| Path | Content |
|---|---|
| `core.toml` | The operator table, the rules and the catalogue of excluded constructs. The tables of this chapter are generated from it |
| `gt4py_conformance/checker.py` | Reference checker: `check_source(text)` for a module, `check_function(f)` for a live function object. It reports the verdict and the rule |
| `gt4py_conformance/adapters.py` | One adapter per implementation |
| `gt4py_conformance/consistency.py` | Rule coverage, header validity, and that this chapter's tables are up to date |
| `tests/core/` | 221 hand-written tests, one module each |
| `expected-failures/` | Per implementation, the tests it is known to fail, with a reason |
| `baselines/gt4py-frontend.jsonl` | The outcome of the gt4py baseline frontend on every test: accept, reject or crash |

Run with:

```text
cd conformance
python -m gt4py_conformance --purepy PATH --mypy PATH --gt4py-python PATH --purepy-suite DIR
```

Each option enables one adapter; without options only the consistency check and
the `checker` and `python` adapters run, and `mypy` if it is on the path.
`--write-chapter` regenerates the tables above. Python 3.12 or newer is needed.

### 6.1 Test format

```python
# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-no-promotion
# status: current
def f(i: int, x: float) -> float:
    return i + x
print(f(1, 1.5))
```

`expect` is the core's verdict and `purepy` is PurePy's, given only when it
differs. `judgement` and `rule` name what an accepting test exercises and what
any other test breaks. Headers are written by hand and are the ground truth; no
tool fills them in.

### 6.2 What each adapter checks

| Adapter | Claim checked |
|---|---|
| `checker` | The reference checker reports the header's verdict and attributes it to the header's rule; `check_definition` accepts the entry of every well-formed module |
| `python` | Every accepted module runs without error; its output becomes the expected output |
| `mypy` | Every accepted module is free of mypy errors |
| `purepy` | The reference implementation reports the header's PurePy verdict, names the same rule for a shared rejection, and prints what Python prints for an accepted module |
| `gt4py-frontend` | With every function decorated as a field operator, gt4py accepts each `current` accepted module, does not yet accept a `proposed` one, and never crashes. Every outcome, including those of rejecting tests, must equal the recorded baseline |
| `purepy-suite` | Over PurePy's own conformance suite: the reference checker accepts no test that PurePy does not accept, and rejects through a shared rule no test that PurePy accepts |

gt4py has no mode for kind `core`, so the `gt4py-frontend` adapter does not ask
it to reject what the core rejects. That direction is checked for field
operators in phase 2. The baseline file still records what gt4py does with
every rejecting test, and it is the evidence for each statement in this chapter
about what the gt4py baseline accepts or rejects.

### 6.3 Results on 2026-12-08

With CPython 3.12.13, mypy 2.4.1, `purepy` 0.27.12 and gt4py at the baseline:

| Check | Result |
|---|---|
| consistency | 221 tests, no problem |
| `checker` | 221 pass |
| `python` | 63 pass; the other 158 are not accepting tests |
| `mypy` | 69 pass (63 accepted, 6 `undefined`) |
| `purepy` | 221 pass |
| `gt4py-frontend` | 69 pass, 12 expected failures, 140 not judged; all 221 outcomes equal the baseline |
| `purepy-suite` | 896 tests read; 34 are well-formed core modules, all accepted by PurePy; 111 are rejected through a shared rule, all rejected by PurePy |

Of the 69 well-formed tests, 49 are `current` and 20 are `proposed`. The 20 fail
on gt4py for the reason their header names: `and`/`or` (5), bare declarations
(4), literal typing (9), and integer `/` returning a float (2).

On all 221 tests the gt4py baseline accepts 89, rejects 120 with a `DSLError`
or because Python itself refuses the definitions, and crashes on 12.

The 12 expected failures are those crashes: gt4py raises something other than a
`DSLError` for an invalid definition. Eleven are frontend defects:

- an unknown field of a dataclass, and an attribute of a scalar or a tuple
  (`AttributeError`, 4 tests);
- a tuple index out of range, positive or negative (`IndexError`, 2 tests);
- a path that does not return (`AssertionError`, "Malformed block statement");
- an expression statement (`TypeError`);
- a `global` statement, and a keyword-only parameter (`AttributeError`);
- a dataclass that inherits its fields (`AttributeError`).

The twelfth comes from the adapter stacking `field_operator` on another
decorator.

PurePy's 896 tests served as an oracle while the checker was written. That
comparison found ten defects in earlier versions of the reference checker that
no hand-written test had caught, among them a rebound predefined name, duplicate
module-level names, and `|` treated as omitted where PurePy types it. A review
found four more that neither suite exercised, among them a local declared later
in a function hiding a module-level name, and duplicate dataclass fields. Each
now has a test. The checker is therefore known to be sound only as far as these
two suites reach.

### 6.4 Not covered

- **Values on gt4py backends.** No core value has been computed by gt4py here.
  That is phase 4, and it needs a decision on how a backend runs a scalar
  function.
- **`undefined` executions.** The six `undefined` tests are declared only: they
  are well-formed everywhere, and nothing checks what an implementation does
  when it runs them. Python and PurePy raise or compute a large integer.
- **Plain callees (E4).** The adapter decorates every function, so it does not
  exercise an undecorated function called from an operator.
- **Lifting (E5).** Outside kind `core`.

## 7. Findings that change the plan

- **The literal decision is refined.** The plan recorded "an integer literal in
  a float context is rounded, as in Python". Python does not round in
  comparisons, so the core requires |n| <= 2**53 instead (section 3.3).
- **E3 has a third case.** A module-level `N: int = 3` captured by a function is
  typed `int32` by the baseline, so `i * N` with `i: int` is rejected. E3 has to
  cover captured constants, not only literals in the source and call arguments.
- **Left out of the core after probing**, each with a test (named in
  parentheses) whose gt4py outcome is in the baseline file:
  - `==` and `!=` on `bool` (`bool_equality`) and `%` on `float`
    (`float_modulo`): valid PurePy, rejected by gt4py;
  - keyword arguments in calls (`call_keyword_argument`): accepted by gt4py,
    rejected by PurePy;
  - `float(i)` and `int(x)` (`var_type_name_called`): not PurePy;
  - `round`, `match` and `assert` (`round_builtin`, `match_statement`,
    `assert_statement`): valid PurePy, rejected by gt4py.
- **gt4py accepts more than the core** when a core function is decorated as a
  field operator. The baseline accepts, for example, a second assignment to a
  local (`assign_twice`), a statement after `return` (`seq_unreachable`), a
  `str` parameter annotation (`type_str`), and `**` with a variable or float
  exponent (`pow_variable_exponent`, `binop_pow_float_exponent`). Whether those
  are valid field operators is a phase-2 question.
- **A defect in `purepy` 0.27.12.** `purepy --check` ends with an internal
  error (`RuntimeError: HOL.undefined`, exit status 1) on `x + --1`. Seen once
  while probing; no test depends on it.
