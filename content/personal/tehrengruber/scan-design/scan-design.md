---
title: Redesign of the vertical scan in gt4py.next
author: sf-n, tehrengruber
tags:
  - scan
  - vertical
  - reduction
  - boundary-conditions
  - windows
  - fusion
  - frontend
  - patterns
  - tridiagonal
  - sedimentation
  - migration
  - workarounds
created: 2026-10-20
status: draft
---

> How the patterns of the
> [[personal/tehrengruber/scan-design/scan-patterns|pattern catalog]] can be
> expressed in gt4py. Reference labels are those of the catalog's
> [[personal/tehrengruber/scan-design/scan-patterns#references|references]].

## Decisions

| Topic | Decision |
| --- | --- |
| Call form | `scan(scan_pass, range=..., init=...)(inputs)`; the name of the pass's decorator is open |
| `@scan_operator` | stays next to `scan`, with `range=(dim, start, stop)` instead of `axis=` and compile-time bounds ([gt4py#3129][gt4py/scan/4]) |
| Range | required, `range=(K, start, stop)`, half-open, integer scalar bounds that may be runtime values ([gt4py#3129][gt4py/scan/4]) |
| Inclusive vs. exclusive | both stay for now; how a scan selects its variant is open |
| Boundary conditions | by the init, preferred; this needs the exclusive scan, which is still open |
| `end=` | proposed (A1.4), open: the value written on the last level of the range, the counterpart of the exclusive init; depends on the exclusive scan |
| Index access | the `index` builtin; how integers and indices mix (range bounds, comparisons) is open |
| Carry and output | jax style `(carry, out)`, opt-in with `split_carry=True`; open: what an exclusive init writes to `out` |
| Reductions | the jax `reduce`, open: whether it takes an init. A fold (not associative, early exit) stays next to it, written `scan(..., fold=True)` here |
| `KView` inputs and carry, history depth | open, and stays open. Depending on it: exclusive scan, the spelling of the preferred boundary conditions, a decorator for the pass |

## Representability with today's `scan_operator`

Each catalog example, classified: can today's **`gt4py.next`**
(`scan_operator` + field operators + program-level code — *not*
`gt4py.cartesian`) express it, with which workarounds, at what cost.

Verdicts:

| Verdict          | Meaning                                                                 |
| ---------------- | ----------------------------------------------------------------------- |
| ✓                | expressible cleanly                                                     |
| ✓ (absorbed)     | clean only because the boundary row is absorbed *algebraically* by the init |
| poor readability | expressible; the workarounds hurt readability only                      |
| poor performance | expressible cleanly; the execution wastes work                          |
| ✗                | not expressible                                                         |

Opinions:

- not ok: We have to solve this, before writing code that way.
- temporarily: Doesn't need to be solved right away.
- ok: We can use the workaround for now and let users use it.

Workaround / blocker labels (each is a row of the
[[personal/tehrengruber/scan-design/scan-discussion#cross-cutting-workarounds|workarounds table]])
are the headings below.

The examples of this section use `@scan_operator(axis=KDim, ...)`, as on
today's `main`. [gt4py#3129][gt4py/scan/4] (open) replaces `axis=` by
`range=(KDim, start, stop)` with compile-time bounds.

Shared preamble (`Column`/`Mask` as in
[[personal/tehrengruber/scan-design/scan-patterns|the catalog]]):

```python
import numpy as np
import gt4py.next as gtx
from gt4py.next import broadcast, exp, where
from gt4py.next.experimental import concat_where

IDim = gtx.Dimension("I")
KDim = gtx.Dimension("K", kind=gtx.DimensionKind.VERTICAL)
Koff = gtx.FieldOffset("Koff", source=KDim, target=(KDim,))
IField = gtx.Field[gtx.Dims[IDim], float]
IKField = gtx.Field[gtx.Dims[IDim, KDim], float]
IKBoolField = gtx.Field[gtx.Dims[IDim, KDim], bool]
```

#### `delay line`

delay-line carry slot(s) for an input read at $k - m$

```python
@gtx.scan_operator(axis=KDim, forward=True, init=(0.0, 0.0))
def _delayed(state: tuple[float, float], x: float) -> tuple[float, float]:
    out, x_km1 = state
    return out + x_km1, x


@gtx.field_operator
def delayed(x: IKField) -> IKField:
    out, _ = _delayed(x)
    return out
```

also: [`discarded carry`](#discarded-carry)

```python
def delayed(x: Column) -> Column:
    out = np.zeros_like(x)
    for k in range(1, x.size):
        out[k] = out[k - 1] + x[k - 1]
    return out
```

Opinion: Ok for now.

#### `pre-shift`

external shift + clamp (materializes a shifted copy)

```python
@gtx.scan_operator(axis=KDim, forward=True, init=0.0)
def _lookahead(state: float, x_kp1: float) -> float:
    return state + x_kp1


@gtx.field_operator
def lookahead(x: IKField, nlev: gtx.int32) -> IKField:
    return _lookahead(concat_where(KDim < nlev - 1, x(Koff[1]), x))
```

also: [`column length`](#column-length)

```python
def lookahead(x: Column) -> Column:
    out = np.empty_like(x)
    s = 0.0
    for k in range(x.size):
        s = s + x[min(k + 1, x.size - 1)]
        out[k] = s
    return out
```

Opinion: Syntax not ok, performance medium (measurement needed).

#### `level counter`

`int32` level counter in the carry

```python
@gtx.scan_operator(axis=KDim, forward=True, init=(0.0, 0))
def from_level(
    state: tuple[float, gtx.int32], x: float, k_start: gtx.int32
) -> tuple[float, gtx.int32]:
    s, k = state
    return s + x if k >= k_start else s, k + 1
```

Note: The index needs to be passed from the very outermost field operator through to where you need the index.

also: [`discarded carry`](#discarded-carry)

```python
def from_level(x: Column, k_start: int) -> Column:
    out = np.empty_like(x)
    s = 0.0
    for k in range(x.size):
        if k >= k_start:
            s = s + x[k]
        out[k] = s
    return out
```

Opinion: Syntax ok. Performance temporarily.

#### `column length`

runtime column length smuggled in (end anchor)

```python
@gtx.scan_operator(axis=KDim, forward=True, init=(0.0, 0))
def last_row(
    state: tuple[float, gtx.int32], x: float, nlev: gtx.int32
) -> tuple[float, gtx.int32]:
    s, k = state
    return 0.5 * s if k == nlev - 1 else s + x, k + 1
```

also: [`level counter`](#level-counter), [`discarded carry`](#discarded-carry)

```python
def last_row(x: Column) -> Column:
    out = np.empty_like(x)
    s = 0.0
    for k in range(x.size - 1):
        s = s + x[k]
        out[k] = s
    out[-1] = 0.5 * s
    return out
```

Opinion: Syntax & performance ok.

#### `seed input`

field-valued init via a level counter + the seed as an extra input

```python
@gtx.scan_operator(axis=KDim, forward=True, init=(0.0, 0))
def _seeded(state: tuple[float, gtx.int32], x: float, seed: float) -> tuple[float, gtx.int32]:
    out, k = state
    return seed if k == 0 else out + x, k + 1


@gtx.field_operator
def seeded(x: IKField, seed: IField) -> IKField:
    out, _ = _seeded(x, broadcast(seed, (IDim, KDim)))
    return out
```

also: [`level counter`](#level-counter), [`broadcast`](#broadcast), [`discarded carry`](#discarded-carry)

```python
def seeded(x: Column, seed: float) -> Column:
    out = np.empty_like(x)
    out[0] = seed
    for k in range(1, x.size):
        out[k] = out[k - 1] + x[k]
    return out
```

Opinion: Syntax not ok, performance not ok (measurement would be useful)

#### `broadcast`

2D argument broadcast to 3D

```python
@gtx.scan_operator(axis=KDim, forward=True, init=0.0)
def _scaled_sum(state: float, x: float, c: float) -> float:
    return state + c * x


@gtx.field_operator
def scaled_sum(x: IKField, c: IField) -> IKField:
    return _scaled_sum(x, broadcast(c, (IDim, KDim)))
```

```python
def scaled_sum(x: Column, c: float) -> Column:  # c: column-constant
    out = np.empty_like(x)
    s = 0.0
    for k in range(x.size):
        s = s + c * x[k]
        out[k] = s
    return out
```

Opinion: Syntax temporarily, performance unclear (needs measurement)

#### `last-level slice`

3D materialization + last-level slice outside the DSL (K removal)

```python
@gtx.scan_operator(axis=KDim, forward=True, init=0.0)
def _running_sum(state: float, x: float) -> float:
    return state + x


# outside the DSL, not even in a program
_running_sum(x, out=tmp, offset_provider={})
column_sum = tmp.ndarray[:, -1]
```

```python
def column_sum(x: Column) -> np.float64:
    return np.sum(x)
```

Opinion: Syntax not ok, performance not ok.

Note: This doesn't allow fusing beyond this pattern.

#### `pass-through carry`

pass-through carry slot (carry *is* the output)

```python
@gtx.scan_operator(axis=KDim, forward=True, init=(0.0, 0.0))
def doubled_sum(state: tuple[float, float], x: float) -> tuple[float, float]:
    s, _ = state
    return s + x, 2.0 * (s + x)
```

also: [`discarded carry`](#discarded-carry)

```python
def doubled_sum(x: Column) -> Column:
    tmp = np.empty_like(x)
    tmp[0] = x[0]
    for k in range(1, x.size):
        tmp[k] = tmp[k - 1] + x[k]
    return tmp * 2
```

Note: Performance-only workaround.
Opinion: Syntax not ok.

#### `discarded carry`

a non-output carry slot, discarded in the wrapping field operator —
implied by any non-output state: a [`delay line`](#delay-line), a
[`level counter`](#level-counter), a search latch, …

```python
@gtx.scan_operator(axis=KDim, forward=True, init=(0.0, False))
def _latched(state: tuple[float, bool], x: float, mask: bool) -> tuple[float, bool]:
    _, hit = state
    hit = hit | mask
    return x if hit else 0.0, hit


@gtx.field_operator
def latched(x: IKField, mask: IKBoolField) -> IKField:
    out, _ = _latched(x, mask)
    return out
```


```python
def latched(x: Column, mask: Mask) -> Column:
    out = np.empty_like(x)
    hit = False
    for k in range(x.size):
        hit = hit or bool(mask[k])
        out[k] = x[k] if hit else 0.0
    return out
```
Opinion: Syntax ok. Performance ok (as long as the discarded output is not materialized).

#### `compile-time unroll`

compile-time unrolling (window terms, table bins)

```python
@gtx.field_operator
def lookup(r: IKField, b0: float, b1: float, t0: float, t1: float, t2: float) -> IKField:
    return where(r <= b0, t0, where(r <= b1, t1, t2))
```

```python
def lookup(r: float, b0: float, b1: float, t0: float, t1: float, t2: float) -> float:
    bounds, table = [b0, b1, np.inf], [t0, t1, t2]
    i = 0
    while r > bounds[i]:
        i += 1
    return table[i]
```

Opinion: Syntax Temporarily. Performance ok.

#### `manual fusion`

performance only via manual fusion into one scan

```python
@gtx.scan_operator(axis=KDim, forward=True, init=(0.0, 0.0))
def two_sums(state: tuple[float, float], x: float, y: float) -> tuple[float, float]:
    sa, sb = state
    return sa + x, sb + y
```

```python
def two_sums(x: Column, y: Column) -> tuple[Column, Column]:
    a, b = np.empty_like(x), np.empty_like(y)
    sa, sb = 0.0, 0.0
    for k in range(x.size):
        sa = sa + x[k]
        a[k] = sa
    for k in range(y.size):
        sb = sb + y[k]
        b[k] = sb
    return a, b
```
Opinion: Syntax ok. Performance ok.

#### `outside the DSL`

a step escapes the DSL entirely (plain numpy)

```python
@gtx.field_operator
def _divide(x: IKField, total: IField) -> IKField:
    return x / broadcast(total, (IDim, KDim))


# outside the DSL, not even in a program
_running_sum(x, out=tmp, offset_provider={})
total = gtx.as_field((IDim,), tmp.ndarray[:, -1])
_divide(x, total, out=out, offset_provider={})
```

also: [`last-level slice`](#last-level-slice), [`broadcast`](#broadcast)

```python
def normalized(x: Column) -> Column:
    return x / np.sum(x)
```
Opinion: Temporarily (case dependent). Performance not ok.

#### `no: data dimension`

dense extra dimension — the scalar body only offers tuple unrolling, which explodes at $O(100)$

#### `no: scatter`

writes at other levels with feedback, $O(K^2)$

#### `no: dynamic index`

a vertical gather at a *runtime* offset — the departure-cell search of the
PPM advection (`upwind_vflux_ppm4gpu`): `jks` is data (sign of `w` picks the
direction, `js` the accumulation length); GT4Py offsets are compile-time
constants (`Koff[-1]`), there is no `Koff[js]`. See
[[personal/tehrengruber/scan-design/scan-patterns#x4|X4]] for the full pattern
and its four blockers.

Classification:

| Ex            | Pattern                       | Verdict today                     | Workarounds / blocker                                                                                                                                  | Proposed design | Relies on |
| ------------- | ----------------------------- | ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ | --- | --- |
| A1.1          | A1, order 2, coupled          | poor readability               | [`delay line`](#delay-line) ×2, [`level counter`](#level-counter)                                                                                      | ✓ | `KView[T, 2]` carry, two-level init at the call |
| A1.2          | A1 staggered ($n \to n+1$)    | poor readability               | [`level counter`](#level-counter), [`pass-through carry`](#pass-through-carry), [`outside the DSL`](#outside-the-dsl)                                  | ✓ in the frontend | `KView` carry, half offsets on inputs (lowering blocked on staggering) |
| A1.3          | A1 staggered, integer indices | poor readability               | [`level counter`](#level-counter), [`pass-through carry`](#pass-through-carry), [`outside the DSL`](#outside-the-dsl)                                  | ✓ | `KView` carry and input, runtime init, range beyond the inputs |
| A1.4          | A1 + neighbour inputs         | poor readability & performance | [`delay line`](#delay-line), [`pre-shift`](#pre-shift)                                                                                                 | ✓ | `KView` carry and inputs (lookahead), `end=` (proposed, open) or `index` |
| A2            | A2 latch                      | poor performance               | — (both branches evaluated at every level: no work skipping)                                                                                           | poor performance, unchanged | `split_carry` for the latch; no work skipping |
| A3            | A3 carry-only state           | poor readability & performance | [`discarded carry`](#discarded-carry) (the slot is emitted and materialized unless the backend elides it)                                              | ✓ | `split_carry` |
| B1            | B1 reduction                  | poor readability & performance | [`last-level slice`](#last-level-slice)                                                                                                                | ✓ | `gtx.sum` / `reduce` |
| B2            | B2 arg-reduction              | poor readability & performance | [`level counter`](#level-counter), [`pass-through carry`](#pass-through-carry), [`last-level slice`](#last-level-slice)                                | ✓ for the reduction | `reduce` over `(x, index(K))`; the gather `z[k_best]` is not covered (X4) |
| B3            | B3 first hit                  | poor readability & performance | [`last-level slice`](#last-level-slice)                                                                                                                | ✓ | a fold with early exit (`fold=True`, `exit_condition=True`), or `reduce` without early exit |
| B4            | B4 masked depth               | poor readability & performance | [`level counter`](#level-counter), [`last-level slice`](#last-level-slice)                                                                             | ✓ | `gtx.sum` with `index` |
| C1            | C1 four regions               | poor readability               | [`level counter`](#level-counter), [`column length`](#column-length) (stride-2 back-substitution: + a handover field → poor readability & performance) | ✓ | `KView[T, 2]` carry, two-level init, range, `concat_where`; or `index` |
| C2            | C2 field seed                 | poor readability & performance | [`seed input`](#seed-input), [`broadcast`](#broadcast)                                                                                                 | ✓ | runtime init at the call (no `KView`) |
| C3            | C3 data-dependent start       | poor readability & performance | [`level counter`](#level-counter), [`broadcast`](#broadcast)                                                                                           | ✓ | `index`, with a `KView` carry; the init variant only for a scalar start as range bound (a per-column bound is open) |
| D1            | D1 window + state             | poor readability & performance | [`delay line`](#delay-line) ×M                                                                                                                          | ✓ if windows of runtime length are supported | `KView` carry, input window `x[0:m]`, range |
| E1            | E1 dense data dim             | ✗                              | [`no: data dimension`](#no-data-dimension)                                                                                                             | ✗, unchanged | tuple of fields, still unrolled per component |
| composition.1 | tridiagonal forward sweep     | poor readability & performance | [`seed input`](#seed-input), [`pre-shift`](#pre-shift), [`column length`](#column-length), [`level counter`](#level-counter)                           | ✓ | `KView` carry and input (lookahead), runtime init, range, `concat_where` |
| composition.2 | back substitution             | ✓ (absorbed)                   | —                                                                                                                                                      | ✓ | `KView` carry, `forward=False`, init from the last level |
| composition.3 | B1 → pointwise broadcast      | poor readability & performance | [`last-level slice`](#last-level-slice), [`outside the DSL`](#outside-the-dsl)                                                                         | ✓ | `gtx.sum` in a field operator |
| composition.4 | independent recurrences × N   | poor readability & performance | [`manual fusion`](#manual-fusion), [`discarded carry`](#discarded-carry) ×13 (unfused: shared work recomputed, one pass per scan)                      | ✓ if the toolchain fuses | `KView` carry, init at the call |
| composition.5 | A1 → B1, one pass             | poor readability & performance | [`pass-through carry`](#pass-through-carry), [`last-level slice`](#last-level-slice), [`manual fusion`](#manual-fusion)                                | ✓ if the toolchain fuses | `KView` carry, init at the call, `gtx.max` |
| composition.6 | horizontal producer → scan    | ✓                              | — (unfused: the intermediate materializes)                                                                                                             | ✓ if the toolchain fuses | `KView` carry, init at the call |
| X1            | X1 melting double loop        | ✗                              | [`no: scatter`](#no-scatter)                                                                                                                           | ✗, unchanged | no proposed form |
| X2            | X2 `while` over table         | poor readability & performance | [`compile-time unroll`](#compile-time-unroll) (all bins evaluated) or [`outside the DSL`](#outside-the-dsl)                                            | unchanged | no proposed form |
| X3            | X3 bounded window             | poor readability & performance | [`compile-time unroll`](#compile-time-unroll) ×M (field op) or [`delay line`](#delay-line) ×M                                                           | unchanged | no proposed form |
| X4            | X4 departure-cell search      | ✗                              | [`no: dynamic index`](#no-dynamic-index)                                                                                                                | ✗, unchanged | no proposed form |

Last two columns: the proposed design (next section). `KView` is proposed, not
decided.


## The patterns in the proposed design

Each example gives the reference, then the gt4py forms: with the init, and
with an if-condition on the index. A `scan(...)` call written outside a field
operator is shorthand for the same call inside one.

Notation, proposed and not decided (see "`KView` inputs" and "`KView` carry"):

- `x: KView[float]`: an input read at other levels, `x[1]` the next and `x[-1]`
  the previous one. An input annotated `float` is read at the current level
  only.
- `out: KView[float]`: the scan's own output so far, `out[-1]` the value
  returned one level ago; `KView[float, m]` allows `out[-m]`.
- `K`: the vertical dimension, a class as in [gt4py#2899][gt4py/dims/1]
  (`KDim` in the previous section); `K(n)` is level `n`, `index(K)` the
  current one. `K.slice(...)` and `K.stop` are proposed here.
- `grid_info.nz`: the number of vertical levels.

Assumptions:

- An omitted `range=` means `(K, 0, grid_info.nz)`; fields are defined on it.
- `KView` carry (open): "with the init" assumes the exclusive scan, "with an
  if-condition" that the pass runs on every level and the `init` is unused.
- Passes on plain scalars and `reduce` binops are `@field_operator`, passes
  with `KView` parameters `@scan_pass`.

#### [[personal/tehrengruber/scan-design/scan-patterns#a1|A1.1]]

```python
# example A1.1
def recurrence(x: Column, y: Column) -> tuple[Column, Column]:
    u, v = np.empty_like(x), np.empty_like(x)
    u[:2], v[:2] = x[:2], y[:2]  # m-level start region: the boundary pattern C1
    for k in range(2, x.size):
        u[k] = x[k] - 0.5 * u[k - 1] * v[k - 1]
        v[k] = y[k] + u[k - 2] * v[k - 1]
    return u, v

# with the init
@scan_pass
def recurrence(state: tuple[KView[float, 2], KView[float, 2]], x: float, y: float):
  u, v = state
  return (x-0.5*u[-1]*v[-1], y + u[-2] * v[-1])

scan(recurrence, init=(x[K(0):K(2)], y[K(0):K(2)]))(x, y)

# with an if-condition on the index
@scan_pass
def recurrence(state: tuple[KView[float, 2], KView[float]], x: float, y: float):
  level = index(K)
  u, v = state
  if level < K(2):
    return x, y
  else:
    return (x-0.5*u[-1]*v[-1], y + u[-2] * v[-1])

scan(recurrence, init=((0.0, 0.0), 0.0))(x, y)  # init never read; two levels for u, one for v
```

#### [[personal/tehrengruber/scan-design/scan-patterns#a1|A1.2]]

```python
# example A1.2 — pseudo-numpy: half indices mark the interface (staggered) grid
p[-1/2] = p_surface
for k in range(n):
    p[k + 1/2] = p[k - 1/2] + rho[k] * g * dz[k]
    
@scan_pass
def example_a1_2(p: KView[float, 1], rho: KView[float], g: float, dz: KView[float]):
    return p[-1] + rho[-1/2] * g * dz[-1/2]

# the 1 in KView[float, 1]: the number of previous levels that can be read (the first level gets the init)
scan(example_a1_2, init=p_surface)(rho, g, dz)

```

#### [[personal/tehrengruber/scan-design/scan-patterns#a1|A1.3]]

```python
# example A1.3
def inclusive(w: Column, seed: float) -> Column:  # n inputs -> n + 1 outputs
    out = np.empty(w.size + 1)
    out[0] = seed  # the init is itself the first output level
    for k in range(1, w.size+1):
        out[k] = out[k-1] + w[k-1]
    return out

# with the init
@scan_pass
def inclusive_pass(out: KView[float], w: KView[float]):
    return out[-1] + w[-1]

@field_operator
def inclusive(seed: float, w: IKField) -> IKField:
    return scan(inclusive_pass, range=(K, w.domain[K].start, w.domain[K].stop + 1), init=seed)(w)

inclusive(seed, w)

# with an if-condition on the index
@scan_pass
def inclusive_pass(out: KView[float], seed: float, w: KView[float], k_start: Index[K]):
    level = index(K)
    if level == k_start:  # the first level of the range, not K(0)
      return seed
    else:
      return out[-1] + w[-1]

k_start = w.domain[K].start
scan(inclusive_pass, range=(K, k_start, w.domain[K].stop + 1), init=0.0)(seed, w, K(k_start))
```

#### [[personal/tehrengruber/scan-design/scan-patterns#a1|A1.4]]

```python
# example A1.4
def neighbour_inputs(x: Column, y: Column) -> Column:
    out = np.zeros_like(x)  # boundary levels: group C
    for k in range(1, x.size - 1):
        out[k] = 0.5 * out[k - 1] + x[k - 1] - y[k + 1]
    return out

# with the init
@scan_pass
def _neighbour_inputs(out: KView[float], x: KView[float], y: KView[float]):
    return 0.5 * out[-1] + x[-1] - y[1]

@field_operator
def neighbour_inputs(x: IKField, y: IKField) -> IKField:
    k_range = (K, x.domain[K].start, x.domain[K].stop)
    return scan(_neighbour_inputs, range=k_range, init=0.0, end=0.0)(x, y)  # first and last level from init and end; `end=` is proposed, not decided

# with an if-condition on the index
@scan_pass
def _neighbour_inputs(out: KView[float], x: KView[float], y: KView[float], grid_info: GridInfo):
    level = index(K)
    if level == K(0) or level == K(grid_info.nz - 1):
        return 0.0
    else:
        return 0.5 * out[-1] + x[-1] - y[1]

@field_operator
def neighbour_inputs(x: IKField, y: IKField, grid_info: GridInfo) -> IKField:
    k_range = (K, x.domain[K].start, x.domain[K].stop)
    return scan(_neighbour_inputs, range=k_range, init=0.0)(x, y, grid_info)  # init never read
```

#### [[personal/tehrengruber/scan-design/scan-patterns#a2|A2]]

```python
# example A2
def activated(q: Column, mask: Mask) -> Column:
    out = np.empty_like(q)
    active: Mask = np.logical_or.accumulate(mask)  # the latch is itself an A1 scan
    out[0] = 0.5 * q[0] if active[0] else q[0]
    for k in range(1, q.size):
        # the active branch stands in for the expensive body; the else is the identity
        out[k] = 0.5 * (out[k - 1] + q[k]) if active[k] else q[k]
    return out

# with the init
@field_operator  # plain carry: inclusive
def activated(carry: tuple[bool, float], q: float, mask: bool):
    active, out_km1 = carry
    active = active | mask
    out = 0.5 * (out_km1 + q) if active else q
    return (active, out), out

# no branch: the first level is 0.5 * (0.0 + q)
_, out = scan(activated, init=(False, 0.0), split_carry=True)(q, mask)

# with an if-condition on the index
@field_operator
def activated(carry: tuple[bool, float], q: float, mask: bool):
    level = index(K)
    active, out_km1 = carry
    active = active | mask
    if level == K(0):
        out = 0.5 * q if active else q
    else:
        out = 0.5 * (out_km1 + q) if active else q
    return (active, out), out  # (carry, out): the latch is carried, never emitted

_, out = scan(activated, init=(False, 0.0), split_carry=True)(q, mask)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#a3|A3]]

```python
# example A3
def fall(q: Column, sink: Column, dt: float) -> Column:
    tend = np.empty_like(q)
    qn_above = 0.0                  # carried, never returned
    for k in range(q.size):
        qn = (q[k] + sink[k] * qn_above) / (1.0 + sink[k])
        tend[k] = (qn - q[k]) / dt  # the wanted output
        qn_above = qn
    return tend

# today: the carry slot is a second output, discarded by the wrapper
@scan_operator(axis=KDim, forward=True, init=(0.0, 0.0))
def _fall(state: tuple[float, float], q: float, sink: float, dt: float) -> tuple[float, float]:
    _, qn_above = state
    qn = (q + sink * qn_above) / (1.0 + sink)
    return (qn - q) / dt, qn

@field_operator
def fall(q: IKField, sink: IKField, dt: float) -> IKField:
    tend, _ = _fall(q, sink, dt)  # discarded carry
    return tend

# decided form (jax style): qn is the carry, tend the out; nothing discarded
@field_operator
def _fall(qn_above: float, q: float, sink: float, dt: float) -> tuple[float, float]:
    qn = (q + sink * qn_above) / (1.0 + sink)
    return qn, (qn - q) / dt

_, tend = scan(_fall, range=(K, 0, grid_info.nz), forward=True, init=0.0, split_carry=True)(q, sink, dt)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#b1|B1]]

```python
# example B1
def column_sum(x: Column) -> np.float64:
    return np.sum(x)  # K removed: one value per column
    
gtx.sum(x, range=(K, 0, grid_info.nz))
```

#### [[personal/tehrengruber/scan-design/scan-patterns#b2|B2]]

```python
# example B2
def argmin_gather(x: Column, z: Column, q: Column) -> Column:
    best, k_best = x[0], 0
    for k in range(1, x.size):
        if x[k] < best:
            best, k_best = x[k], k
    # the index as a region bound, the gathered value as a per-level threshold
    return np.where(np.arange(x.size) < k_best, np.minimum(q, z[k_best]), q)
    
@field_operator  # the binop of a reduce
def smaller(a: tuple[float, Index[K]], b: tuple[float, Index[K]]) -> tuple[float, Index[K]]:
    return a if a[0] <= b[0] else b  # on a tie the earlier level wins

@field_operator
def argmin_gather(x: IKField, z: IKField, q: IKField) -> IKField:
    best, k_best = reduce(smaller, (x, index(K)), range=(K, x.domain[K].start, x.domain[K].stop))
    return where(index(K) < k_best, minimum(q, z[k_best]), q)  # k_best is per column: a mask, not a region
```

#### [[personal/tehrengruber/scan-design/scan-patterns#b3|B3]]

```python
# example B3
def first_hit(h: Column, p: Mask, fill: float) -> np.float64:
    for k in range(h.size):  # reversed(range(...)) -> last hit
        if p[k]:
            return np.float64(h[k])
    return np.float64(fill)

@field_operator
def _first_hit(_: tuple[bool, float], h: float, p: bool, fill: float):
    if p:
        return True, h
    return False, fill

# fold with early exit at the first True
hit, value = scan(_first_hit, init=(False, fill), fold=True, exit_condition=True)(h, p, fill)

# as a reduction: no early exit
@field_operator
def first(a: tuple[bool, float], b: tuple[bool, float]) -> tuple[bool, float]:
    return a if a[0] else b

@field_operator
def first_hit(h: IKField, p: IKBoolField, fill: float) -> IField:
    hit, value = reduce(first, (p, h), range=(K, h.domain[K].start, h.domain[K].stop))
    return where(hit, value, fill)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#b4|B4]]

```python
# example B4
def masked_sum(w: Column, depth: int) -> np.float64:  # depth: per-column, runtime
    s = np.float64(0.0)
    for k in range(depth):  # data-dependent trip count
        s = s + w[k]
    return s

# an index compared with an `int32` field: open whether this is allowed or needs K(depth)
gtx.sum(where(index(K) < depth, w, 0.0), range=(K, 0, grid_info.nz))
```

#### [[personal/tehrengruber/scan-design/scan-patterns#c1|C1]]

```python
# example C1
def regions(x: Column) -> Column:  # n >= 5
    out = np.empty_like(x)
    n = x.size
    out[:2] = x[:2]  # two-level start region
    for k in range(2, n - 2):  # branch-free interior
        out[k] = 0.5 * out[k - 1] + x[k]
    out[n - 2] = out[n - 3] - x[n - 2]  # second to last: its own body
    out[n - 1] = out[n - 2] + x[n - 1]  # last level: another body
    return out

# with the init
# KView[float, 2]: m = 2 for the two init levels, although the pass reads only out[-1] (open, see "`KView` carry")
@scan_pass
def _regions(out: KView[float, 2], x: float):
    return 0.5 * out[-1] + x

@field_operator
def regions(x: IKField, grid_info: GridInfo) -> IKField:
    interior = scan(_regions, range=(K, x.domain[K].start, x.domain[K].stop - 2), init=x[K(0):K(2)])(x)
    second_last = interior(Koff[-1]) - x  # read on the second to last level
    last = second_last(Koff[-1]) + x  # read on the last level
    return concat_where(K < grid_info.nz - 2, interior, concat_where(K < grid_info.nz - 1, second_last, last))

# with an if-condition on the index
@scan_pass
def regions(out: KView[float], x: float, grid_info: GridInfo):
    level = index(K)
    if level < K(2):
        return x
    elif level == K(grid_info.nz - 2):
        return out[-1] - x
    elif level == K(grid_info.nz - 1):
        return out[-1] + x
    else:
        return 0.5 * out[-1] + x

scan(regions, init=0.0)(x, grid_info)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#c2|C2]]

```python
# example C2
def seeded(dz_rho_g: Column, p_surface: float) -> Column:
    out = np.empty_like(dz_rho_g)
    out[0] = p_surface * np.exp(dz_rho_g[0])  # the boundary value *is* the init
    for k in range(1, dz_rho_g.size):
        out[k] = out[k - 1] * np.exp(dz_rho_g[k])
    return out

@field_operator  # plain scalars: a field operator (gt4py#3065)
def seeded_pass(p: float, dz_rho_g: float) -> float:
    return p * exp(dz_rho_g)

@field_operator
def seeded(dz_rho_g: IKField, p_surface: IField) -> IKField:
    return scan(seeded_pass, init=p_surface)(dz_rho_g)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#c3|C3]]

```python
# example C3
def start_at(x: Column, k_start: int, seed: float) -> Column:
    # k_start: per column, any level in 0 .. n-1, or n for "this column never starts"
    out = np.zeros_like(x)
    if k_start < x.size:
        out[k_start] = seed  # the recurrence starts mid-column, at a level that is data
    for k in range(k_start + 1, x.size):
        out[k] = 0.5 * out[k - 1] + x[k]
    return out

# with the init: only for a scalar k_start, one start level for all columns
@scan_pass
def start_at(out: KView[float], x: float):
    return 0.5 * out[-1] + x

@field_operator
def seeded(k_start: gtx.int32, x: IKField, seed: IField) -> IKField:
    # the bounds of `range=` are integer scalars (gt4py#3129)
    started = scan(start_at, range=(K, k_start, x.domain[K].stop), init=seed)(x)
    # the scan is undefined below k_start: the 0.0 of the reference is filled outside it
    return concat_where(K < k_start, 0.0, started)

# The per-column k_start of the reference is not covered by this variant, only by the
# if-condition variant below: a per-column bound is a mask, not a range (open, "Range of the scan").
seeded(k_start, x, seed)

# with an if-condition on the index
@scan_pass
def start_at(out: KView[float], k_start: Index[K], x: float, seed: float):
    level = index(K)
    if level < k_start:
        return 0.0
    elif level == k_start:
        return seed
    else:
        return 0.5 * out[-1] + x

# k_start is per-column data: tested in the pass
# k_start is an `int32` field compared with an index: open whether this is allowed or needs K(k_start)
scan(start_at, range=(K, x.domain[K].start, x.domain[K].stop), init=0.0)(k_start, x, seed)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#d1|D1]]

```python
# example D1
def windowed_scan(x: Column, m_max: int) -> Column:  # x carries m_max - 1 lookahead levels
    n = x.size - m_max + 1
    out = np.empty(n)
    out[0] = np.sum(x[0:m_max])
    for k in range(1, n):
        out[k] = 0.5 * out[k - 1] + np.sum(x[k : k + m_max])  # lookahead window
    return out

# with the init
@scan_pass
def windowed_scan(out: KView[float], x: KView[float], m_max: int):
    # lookahead window over the input: a `KView` window (open), a local dimension and not a vertical range,
    # so it is reduced without `range=` (see Reductions, "Local")
    window = gtx.sum(x[0:m_max])
    return 0.5 * out[-1] + window

# x is defined on K[0:n + m_max - 1]: the input carries the lookahead levels
scan(windowed_scan, range=(K, 0, n), init=gtx.sum(x, range=(K, 0, m_max)))(x, m_max)

# with an if-condition on the index
@scan_pass
def windowed_scan(out: KView[float], x: KView[float], m_max: int):
    level = index(K)
    window = gtx.sum(x[0:m_max])  # lookahead window over the input, as above
    if level == K(0):
        return window
    else:
        return 0.5 * out[-1] + window

# x is defined on K[0:n + m_max - 1]: the input carries the lookahead levels
scan(windowed_scan, range=(K, 0, n), init=0.0)(x, m_max)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#e1|E1]]

```python
# example E1
# 140 = RRTMG LW; in PMAP the count is read from the gas-optics file at runtime
ComponentField = np.ndarray[tuple[Literal[140], int], np.dtype[np.float64]]  # (component, K)


def per_component(a: ComponentField, b: ComponentField) -> ComponentField:
    out = np.empty_like(b)
    out[:, 0] = b[:, 0]
    for k in range(1, b.shape[1]):
        out[:, k] = a[:, k] * out[:, k - 1] + b[:, k]  # one A1 per (column, component)
    return out

# with the init
# the dense dimension as a tuple of fields, the pass a tuple comprehension
@scan_pass
def per_component(out: tuple[KView[float], ...], a: tuple[KView[float], ...], b: tuple[KView[float], ...]):
    return tuple(a_i[0] * o[-1] + b_i[0] for a_i, o, b_i in zip(a, out, b))

scan(per_component, init=tuple(b_i[K(0)] for b_i in b))(a, b)

# with an if-condition on the index
# the dense dimension as a tuple of fields, the pass a tuple comprehension
@scan_pass
def per_component(out: tuple[KView[float], ...], a: tuple[KView[float], ...], b: tuple[KView[float], ...]):
    level = index(K)
    if level == K(0):
        return tuple(b_i[0] for b_i in b)
    else:
        return tuple(a_i[0] * o[-1] + b_i[0] for a_i, o, b_i in zip(a, out, b))

scan(per_component, init=(0.0,) * N_COMPONENTS)(a, b)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#composition|composition.1]]

```python
# example composition.1
def forward_sweep(x: Column, y: Column, surface: float) -> Column:
    out = np.empty_like(x)
    n = x.size
    out[0] = surface * x[0]  # C1 peeled first row, seeded by data (C2)
    for k in range(1, n - 1):  # branch-free interior
        out[k] = 0.5 * out[k - 1] + x[k] * y[k + 1]  # A1 recurrence + lookahead input
    out[n - 1] = out[n - 2] + x[n - 1]  # C1 end-anchored row: no y[n] to read
    return out

# with the init
@scan_pass
def _forward_sweep(out: KView[float], x: float, y: KView[float]):
    return 0.5 * out[-1] + x * y[1]

@field_operator
def forward_sweep(x: IKField, y: IKField, surface: IField) -> IKField:
    k_range = (K, x.domain[K].start, x.domain[K].stop - 1)
    interior = scan(_forward_sweep, range=k_range, init=surface * x[K(0)])(x, y)
    # the end anchor as a domain split: the last row reads the interior's final value
    return concat_where(K < x.domain[K].stop - 1, interior, interior(Koff[-1]) + x)

# with an if-condition on the index
@scan_pass
def forward_sweep(out: KView[float], x: float, y: KView[float], surface: float, grid_info: GridInfo):
    level = index(K)
    if level == K(0):
        return surface * x
    elif level == K(grid_info.nz - 1):
        return out[-1] + x  # no y[1] to read: the branch bounds the extent
    else:
        return 0.5 * out[-1] + x * y[1]

scan(forward_sweep, init=0.0)(x, y, surface, grid_info)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#composition|composition.2]]

```python
# example composition.2
def back_substitution(e: Column, f: Column) -> Column:  # f: the forward sweep's output
    out = np.empty_like(f)
    out[-1] = f[-1]
    for k in range(f.size - 2, -1, -1):
        out[k] = e[k] * out[k + 1] + f[k]
    return out

# with the init
@scan_pass
def back_substitution(out: KView[float], e: float, f: float):
    return e * out[1] + f

scan(back_substitution, forward=False, init=f[K.slice(-1)])(e, f)  # init: the last level, visited first; `K.slice` is proposed

# with an if-condition on the index
@scan_pass
def back_substitution(out: KView[float], e: float, f: float, grid_info: GridInfo):
    level = index(K)
    if level == K(grid_info.nz - 1):
        return f
    else:
        return e * out[1] + f

scan(back_substitution, forward=False, init=0.0)(e, f, grid_info)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#composition|composition.3]]

```python
# example composition.3
def normalized(x: Column) -> Column:
    return x / np.sum(x)  # the column-constant broadcast back over K

x / gtx.sum(x, range=(K, 0, grid_info.nz))
```

#### [[personal/tehrengruber/scan-design/scan-patterns#composition|composition.4]]

```python
# example composition.4
def species(q: Column, rho: Column) -> Column:
    out = np.empty_like(q)
    out[0] = q[0]
    for k in range(1, q.size):
        out[k] = out[k - 1] * np.sqrt(rho[k]) + q[k]  # shared work, recomputed per species
    return out

# with the init
@scan_pass
def species(out: KView[float], q: float, rho: float):
    return out[-1] * sqrt(rho) + q

# written per species; fusing the calls (and the shared sqrt) is the toolchain's job
a = scan(species, init=q_a[K(0)])(q_a, rho)
b = scan(species, init=q_b[K(0)])(q_b, rho)

# with an if-condition on the index
@scan_pass
def species(out: KView[float], q: float, rho: float):
    level = index(K)
    if level == K(0):
        return q
    else:
        return out[-1] * sqrt(rho) + q

scan(species, init=0.0)(q, rho)
```

```python
# example composition.4 (fused)
def species_fused(q: Stack, rho: Column) -> Stack:  # = np.stack([species(qi, rho) for qi in q])
    out = np.empty_like(q)
    out[:, 0] = q[:, 0]
    for k in range(1, q.shape[1]):
        shared = np.sqrt(rho[k])  # one k-loop, the shared work computed once
        out[:, k] = out[:, k - 1] * shared + q[:, k]
    return out
```

#### [[personal/tehrengruber/scan-design/scan-patterns#composition|composition.5]]

```python
# example composition.5
def peak(a: Column, x: Column) -> tuple[Column, np.float64]:
    out = np.empty_like(x)
    out[0] = x[0]
    for k in range(1, x.size):
        out[k] = a[k] * out[k - 1] + x[k]  # A1
    return out, np.float64(np.max(out))  # B1 over its per-level output

# with the init
@scan_pass
def running(out: KView[float], a: float, x: float):
    return a * out[-1] + x

@field_operator
def peak(a: IKField, x: IKField):
    out = scan(running, init=x[K(0)])(a, x)
    return out, gtx.max(out, range=(K, x.domain[K].start, x.domain[K].stop))  # one pass if the toolchain fuses scan and reduction

# with an if-condition on the index
@scan_pass
def running(out: KView[float], a: float, x: float):
    level = index(K)
    if level == K(0):
        return x
    else:
        return a * out[-1] + x

scan(running, init=0.0)(a, x)
```

```python
# example composition.5 (fused)
def peak_fused(a: Column, x: Column) -> tuple[Column, np.float64]:  # = peak, one pass
    out = np.empty_like(x)
    out[0] = x[0]
    total = out[0]  # the accumulator: the only state never emitted per level
    for k in range(1, x.size):
        out[k] = a[k] * out[k - 1] + x[k]
        total = max(total, out[k])
    return out, total
```

#### [[personal/tehrengruber/scan-design/scan-patterns#composition|composition.6]]

```python
# example composition.6
def div_then_scan(flux: Stack, a: Column) -> Stack:
    g: Stack = flux[1:, :] - flux[:-1, :]  # horizontal-offset producer, materialized
    out = np.empty_like(g)
    out[:, 0] = g[:, 0]
    for k in range(1, g.shape[1]):
        out[:, k] = a[k] * out[:, k - 1] + g[:, k]  # A1 per column
    return out

@scan_pass  # running, as in composition.5
def running(out: KView[float], a: float, x: float):
    return a * out[-1] + x

@field_operator
def div_then_scan(flux: IKField, a: IKField) -> IKField:
    g = flux(Ioff[1]) - flux  # horizontal-offset producer
    return scan(running, init=g[K(0)])(a, g)  # fuses into the scan's k-loop: columns stay independent
```

```python
# example composition.6 (fused)
def div_then_scan_fused(flux: Stack, a: Column) -> Stack:  # = div_then_scan
    out: Stack = np.empty((flux.shape[0] - 1, flux.shape[1]))
    out[:, 0] = flux[1:, 0] - flux[:-1, 0]
    for k in range(1, flux.shape[1]):
        # the offset read moves into the k-loop: it gathers *inputs* of the
        # neighbouring columns, so the columns stay independent
        out[:, k] = a[k] * out[:, k - 1] + (flux[1:, k] - flux[:-1, k])
    return out
```

#### [[personal/tehrengruber/scan-design/scan-patterns#x1|X1]]

```python
# example X1
T_MELT = 273.15


def melt(qice: Column, qrain: Column, temperature: Column) -> None:
    for k in range(qice.size):  # source levels, upward
        if qice[k] <= 0.0:
            continue
        for m in range(k - 1, -1, -1):  # receiving levels, downward
            if temperature[m] < T_MELT:
                break  # data-dependent exit
            amount = min(qice[k], temperature[m] - T_MELT)  # reads *updated* state
            qice[k] -= amount  # write at k
            qrain[m] += amount  # write at m
            temperature[m] -= amount  # ... and re-read by later k iterations
            if qice[k] <= 0.0:
                break
```

#### [[personal/tehrengruber/scan-design/scan-patterns#x2|X2]]

```python
# example X2
def rh_lookup(rh: float, bounds: Column, table: Column) -> np.float64:
    # bounds: ascending upper edge of each humidity bin, last one +inf
    # table: one tabulated coefficient per bin (N_RH rows, compile-time constant)
    i = 0
    while rh > bounds[i]:  # (1) data-dependent search for the bin
        i += 1
    return np.float64(table[i])  # (2) what the index is for: a computed-index gather
```

#### [[personal/tehrengruber/scan-design/scan-patterns#x3|X3]]

```python
# example X3
def box_flux(phi: Column, z: Column, v: Column, dt: float, m_max: int) -> Column:
    out = np.empty_like(phi)
    for k in range(phi.size):
        lo = max(k - m_max + 1, 1)  # M = max Courant number; clipped at the model top
        z_up = np.minimum(z[lo - 1 : k], z[k] + np.abs(v[lo : k + 1]) * dt)
        z_low = np.minimum(z[lo : k + 1], z_up)
        out[k] = -np.sum(phi[lo : k + 1] * (z_up - z_low))
    return out
```


#### [[personal/tehrengruber/scan-design/scan-patterns#x4|X4]]

```python
# example X4
def departure_cell(phi, cellmass, w):
    cfl, iflx = np.zeros_like(w), np.zeros_like(w)
    for k in range(1, phi.size):
        step = 1 if w[k] > 0 else -1
        mass, jks = w[k], (k if step > 0 else k - 1)
        while abs(mass) >= cellmass[jks] and 0 <= jks + step < phi.size:  # blockers 1, 3
            mass -= step * cellmass[jks]
            jks += step
            cfl[k] += step
        for n in range(int(abs(cfl[k]))):  # blocker 4: trip count is data
            j = k + n if step > 0 else k - 1 - n  # blocker 2: runtime offset
            iflx[k] += step * phi[j] * cellmass[j]
    return iflx, cfl
```


## Requirements

In the "needs" tables: F = frontend syntax, T = type system, D = domain/extent
analysis, L = lowering.

### Call form of the scan and runtime init

**Decision (25 Nov):** Option 4, JAX-scan style. Open: the name of the pass's
decorator, see "Names".

#### Option 4 (chosen): `scan` builtin applied to a scan pass (the form used in Boundary conditions, Option 1):

```python
@scan_pass  # decorator of the per-level function, see "Names" below
def _interior(out: KView[float], x: float) -> float:
    return 0.5 * out[-1] + x

@field_operator
def two_sided(x: IKField, seed: float, top: float) -> IKField:
    k_range = (K, x.domain[K].start, x.domain[K].stop - 1)
    interior = scan(_interior, range=k_range, forward=True, init=seed)(x)  # the call form of gt4py#3065 (merged, there with axis=); range= is gt4py#3129 (open)
    # other spellings of the same call:
    # interior = scan(_interior, x, init=seed, forward=True, range=k_range)
    # interior = scan_op(x, init=seed, forward=True, range=k_range)(_interior)
    return concat_where(K < x.domain[K].stop - 1, interior, top)  # top BC outside the scan
```

The scan arguments `init`, `forward` and `range` go to the builtin; the pass's
decorator takes none. In the `KView` proposal the carry annotation of the pass
still fixes the variant, `m` and the direction (`out[-1]` forward, `out[1]`
backward). The three spellings differ only in where the
pass and the inputs go; this document uses the first
([gt4py#3065][gt4py/scan/1]).

- Advantages:
  - all scan arguments in one place
  - the pass is reusable for either direction or another range (with a
    `KView` carry: another range only)
  - mirrors `jax.lax.scan`
  - in the gt4py#3065 form `scan(scan_pass, ...)` has the type of a scan operator,
    so the inputs are checked as for `@scan_operator`
- Disadvantages:
  - a second way to write a scan next to `@scan_operator`
  - a pass with `KView` parameters is not callable on its own
  - in the one-call form the builtin is variadic over the pass's inputs, so
    checking `x` against `_interior` needs the builtin typed from the pass's
    signature

#### Names

The names follow havogt's PR stack, which starts at
[gt4py#3065][gt4py/scan/1]:

- `scan`: the builtin, called inside a field operator.
- *scan pass*: the per-level function given to `scan`, carry first.
- `@scan_operator`: the decorator form, a scan pass with its scan arguments
  fixed at the definition. It stays next to `scan`, with compile-time
  bounds; runtime bounds need the call-site `scan` (see "Range of the scan").

In the stack a scan pass is a `@field_operator` on scalars; there is no
decorator for it. A pass with `KView` parameters (`out[-1]`, `x[1]`) is not a
field operator on its own. Open: either `@field_operator` accepts `KView`
parameters when used as a pass, or such a pass gets its own decorator.
Candidates for the decorator:

- `scan_pass`, `scan_body`: say what the function is for; not reusable outside
  a scan. `scan_pass` is the stack's name for the role.
- `scalar_operator`: says what the function is, a per-level function on scalars
  and `KView`s, in line with `field_operator` and `scan_operator`. Such a
  function is also callable from a field operator on K-less values, which
  removes the `*_scalar` field-operator twins workaround.

Recommendation, if `KView` is adopted: `@scan_pass` for a pass with `KView`
parameters; a pass on plain scalars stays a `@field_operator`, as in the
stack. One `scan` builtin suffices if the inclusive or exclusive variant
follows the carry annotation (`KView` carry: exclusive). Separate names `scan_exclusive`/`scan_inclusive`
only if the variant should be visible at the call. Which of the two is open
with the selector (see "Inclusive vs. exclusive"); this document writes
`scan` everywhere.

#### Option 1: Define scan_operator inside field_operator:

> [!note]- Not chosen: Option 1, scan_operator defined inside the field operator
>
> ```python
> @field_operator
> def two_sided(x: IKField, seed: float, top: float) -> IKField:
>     @scan_operator(init=seed)
>     def _interior(out: KView[float], x: float) -> float:
>         return 0.5 * out[-1] + x
>
>     interior = _interior(x, range=(K, x.domain[K].start, x.domain[K].stop - 1))
>     return concat_where(K < x.domain[K].stop - 1, interior, top)
> ```
>
> - Advantages:
>   - `seed` is simply in scope, no new argument or keyword
>   - the pass sits next to its only use
> - Disadvantages:
>   - nested `def` is not supported today (closure capture and typing of
>     captured variables are new frontend work)
>   - the pass cannot be reused in another field operator

#### Option 2: `init=` at the call of the scan operator:

> [!note]- Not chosen: Option 2, init at the call of the scan operator
>
> ```python
> @scan_operator(forward=True)  # forward stays in the decorator, init and range move to the call
> def _interior(out: KView[float], x: float) -> float:
>     return 0.5 * out[-1] + x
>
>
> @field_operator
> def two_sided(x: IKField, seed: float, top: float) -> IKField:
>     interior = _interior(x, init=seed, range=(K, x.domain[K].start, x.domain[K].stop - 1))  # init checked against the carry annotation
>     return concat_where(K < x.domain[K].stop - 1, interior, top)
>
>
> two_sided(x, seed, top)
> ```
>
> A decorator default (`@scan_operator(forward=True, init=0.0)`)
> stays possible; the call-site `init=` overrides it.
>
> - Advantages:
>   - smallest change, `init` is already an argument of the scan in the lowering
>   - the pass stays reusable
>   - `init` is type-checked against the carry annotation
> - Disadvantages:
>   - the scan parameters are split between decorator (`forward`) and
>     call (`init`, `range`)
>   - the precedence of a decorator default over the call-site value has to be
>     defined

#### Option 3: Pass init as String -> becomes implicit parameter of the function (Type?):

> [!note]- Not chosen: Option 3, init passed as a string
>
> ```python
> @scan_operator(init="seed")
> def _interior(out: KView[float], x: float) -> float:
>     return 0.5 * out[-1] + x
>
>
> @field_operator
> def two_sided(x: IKField, seed: float, top: float) -> IKField:
>     interior = _interior(x, seed=seed, range=(K, x.domain[K].start, x.domain[K].stop - 1))  # type of `seed` = type of the carry
>     return concat_where(K < x.domain[K].stop - 1, interior, top)
> ```
>
> For a `KView[float, m]` carry with `m > 1` or a tuple carry the implicit parameter would have to be `m` levels or a tuple, which a bare name cannot express.
>
> - Advantages:
>   - the call looks like an ordinary keyword argument
>   - the pass names what it needs
> - Disadvantages:
>   - a string-typed API with no static checking
>   - the type comes only from the carry annotation
>   - `m`-level and tuple inits cannot be named
>   - an expression parser is needed if expressions are allowed

#### What each variant needs

| Option | F | T | L |
| --- | --- | --- | --- |
| 1 nested `def` | nested `def` in `field_operator`, closure capture | captured variables typed from the enclosing scope | hoisting of the nested scan |
| 2 call-site `init=` | `init=` keyword at the call, decorator init optional | checked against the carry annotation | nothing, `init` is already a scan argument |
| 3 string | string -> implicit keyword parameter; expression parser if expressions are allowed | type from the carry annotation, no static checking | nothing |
| 4 `scan` builtin | `scan(scan_pass, range=, forward=, init=)(inputs)` builtin; a decorator for passes with `KView` parameters | `scan(scan_pass, ...)` typed as a scan operator from the pass's signature (inputs, carry) | a stencil cannot reference outer symbols, so a runtime `init` is passed as an argument of the scan ([gt4py#3066][gt4py/scan/2], open: `init` a scalar or a field without the scan dimension) |

### Range of the scan

```python
scan(scan_pass, range=(K, k_start, k_end), init=0.0)(w)
```

- `range=(K, start, stop)`: half-open, replaces `axis=`
  ([gt4py#3129][gt4py/scan/4], open; supersedes [gt4py#3067][gt4py/scan/3]).
  Required: a default would need forward domain inference.
- Bounds: integer scalars, may be runtime values, e.g.
  `(K, x.domain[K].start, x.domain[K].stop - 1)`; compile-time for
  `@scan_operator`.
- The result is defined on the range only; reading it outside is an error.
- Examples that omit `range` mean `(K, 0, grid_info.nz)`.
- Per-column bounds (C3): not accepted, the start is tested in the pass.
  Open: whether they are ever accepted as a mask.

#### What it needs

| Variant | F | T | D | L |
| --- | --- | --- | --- | --- |
| `range=` | `range=` keyword; access to the domain of a field for relative bounds | `(vertical dimension, int, int)` | the range is kept, not replaced by the one the consumers ask for | the bounds become the K range of the scan's domain |

### Inclusive vs. exclusive

**Decision (25 Nov):** both variants stay in the frontend for now. How a scan
selects its variant is open. Proposed: by the carry annotation, a `KView` carry
is exclusive, a plain carry is inclusive (reading (a) in "`KView` carry"; the
if-condition examples assume another reading, see the assumptions at the top
of "The patterns in the proposed design"). Folds (`fold=True`, B1–B4) are always
inclusive: they write no level, so the init is only the carry before the first
level (see "`reduce` and `fold` (B1–B4)" under Reductions).

#### Option 1: Inclusive scan 

The pass computes every level, including the first. `init` is the carry read at
the first level and is never written (today's `scan_operator`, `jax.lax.scan`,
Haskell `mapAccumL`).

- Advantages:
  - no branch when the first level is the pass applied to a neutral seed
    (`✓ (absorbed)` verdicts)
- Disadvantages:
  - any other first level (`out[0] = seed`) needs an `if` on the index

#### Option 2: Exclusive scan

`init` is the output on the first `m` levels; the pass computes the rest
(`KView[T, m]` carry; Haskell `scanl`, Blelloch's exclusive scan with the
identity as init).

- Advantages:
  - any first level without a branch
  - `init` may be an expression of the inputs at the first level
    (`2 * inp[K(0)]`)
- Disadvantages:
  - a first level that is the pass applied to a seed is restated in the init

#### Example: tridiagonal forward sweep

```python
@field_operator
def forward_sweep(state: tuple[float, float], a: float, b: float, c: float, d: float) -> tuple[float, float]:
    q_km1, dp_km1 = state
    norm = 1.0 / (b + a * q_km1)
    return -c * norm, (d - a * dp_km1) * norm

scan(forward_sweep, init=(0.0, 0.0))(a, b, c, d)  # inclusive: neutral seed

@scan_pass
def forward_sweep(out: tuple[KView[float], KView[float]], a: float, b: float, c: float, d: float) -> tuple[float, float]:
    q, dp = out
    norm = 1.0 / (b + a * q[-1])
    return -c * norm, (d - a * dp[-1]) * norm

scan(forward_sweep, init=(-c[K(0)] / b[K(0)], d[K(0)] / b[K(0)]))(a, b, c, d)  # exclusive: first level restated
```

For a seeded first level see Boundary Conditions, Option 1 (exclusive) and
Option 2 (inclusive) below.

#### Comparison

Both are equally expressive: inclusive with pass `f` and seed `s` equals
exclusive with `init=f(s, x[K(0)])`; exclusive with `init=v` equals inclusive
with `if level == K(0): return v`. The choice only decides where a first level
that differs from the pass is written: in the `init` (exclusive) or in a branch
of the pass (inclusive). Literature and sources:
[[personal/tehrengruber/scan-design/scan-discussion|scan discussion]], 30 Oct,
TODO 1.

#### What each variant needs

| Variant | F | T | D | L |
| --- | --- | --- | --- | --- |
| Inclusive | nothing (today's semantics); a first level that differs from the pass needs index access, see "Index access" | `init` has the carry type | – | nothing |
| Exclusive | field-valued `init`, K-literal slicing in `__getitem__` of fields (`x[K(0)]`, `x[K(0):K(2)]`) with relative slicing (`f[K.slice(-1)]`), `K(...)` of a runtime scalar for a single level (`x[K(k0)]`), tuple comprehensions over `range(<literal>)` unrolled at compile time (`tuple(x[K(k0 + i)] for i in range(m))`), `m`-level init forms | a K domain of static length for literal slices (e.g. `Field[Dims[IDim, K[2]], T]`, spelling open), so that the init can be checked against `m`; `init` checked against the carry annotation, `m` levels of `T` per `KView[T, m]` slot (plain slots of a tuple carry keep the inclusive init, A2) | an init slice is a sub-domain of the input, no extent beyond it; the init occupies the first `m` levels of the range, the pass runs on the rest; a `range=` beyond the inputs when the output is longer than them (A1.3) | write the init levels, start the pass at level `m` |

### Slicing fields at K levels

The exclusive init is a field slice at given K levels (`init=x[K(0)]`,
`init=f[K.slice(-1)]`):

- `K(n)` is an absolute coordinate in the field's K domain. K domains may start
  below zero, so a negative literal is a legal coordinate, never "from the
  end". `n` may be a runtime scalar for a single level (`x[K(k0)]`); the
  bounds of a range must be literals. `x[K(0)]` and `x[K(0):K(2)]`
  are the spellings of [gt4py#2899][gt4py/dims/1] (open), which also writes
  the range as `x[K[0:2]]`.
- `K.slice(...)` is relative to the field's K domain, python-style:
  `f[K.slice(-1)]` is the last level. Proposed here: gt4py#2899 has no
  relative slicing.
- One level (`x[K(0)]`, `f[K.slice(-1)]`) gives a K-less field (`IField`). A
  range (`x[K(0):K(2)]`, `x[K.slice(-2, None)]`) gives a field whose K domain
  has a *static* length (2 here).

What it needs: the "Exclusive" row of the table above. How the slice length
is checked against the level count `m` of the carry: "`KView` carry".
[gt4py#3066][gt4py/scan/2] (open) accepts a K-less `init` and rejects one over
the scan dimension, so the multi-level slice goes beyond it.

### Boundary conditions

**Decision (25 Nov):** Option 1 preferred.

What the preference rests on: Option 1 needs the exclusive scan, and how a
scan selects that variant is open (see "Inclusive vs. exclusive"). The example
below uses the proposed selector, a `KView` carry, which is open and stays
open. Without `KView` the same pass with a plain carry (`out_km1: float`)
needs a keyword or a second builtin to be exclusive (see "Names"). The
preference is for the init style, not for one of these spellings.

```python
def two_sided(x: Column, bottom: float, top: float) -> Column:
    out = np.empty_like(x)
    out[0] = bottom  # bottom BC
    for k in range(1, x.size - 1):
        out[k] = 0.5 * out[k - 1] + x[k]
    out[-1] = top  # top BC
    return out
```

#### Option 1 (preferred): Using init:

```python
@scan_pass
def _interior(out: KView[float], x: float) -> float:
    return 0.5 * out[-1] + x

@field_operator
def two_sided(x: IKField, bottom: float, top: float) -> IKField:
    k_range = (K, x.domain[K].start, x.domain[K].stop - 1)
    # exclusive by the `KView` carry (proposed selector): first level written from init, pass on the rest of k_range
    interior = scan(_interior, range=k_range, init=bottom)(x)
    return concat_where(K < x.domain[K].stop - 1, interior, top)  # top BC outside the scan
```

- Advantages:
  - the pass is branch-free and needs no index access
  - better compatibility with JAX
  - the pass never runs on the first level, so `out[-1]` needs no guard there
- Disadvantages:
  - covers only the boundary at the start of the scan; anything else needs
    `concat_where`, or `end=` (proposed in A1.4, not decided: the value written on the last
    level of the range, the counterpart of the exclusive `init`)
  - needs the exclusive scan, whose selector is open
  - needs a runtime `init` (decided: Option 4 of "Call form of the scan and
    runtime init")

#### Option 2: Using if-condition:

> [!note]- Not preferred: Option 2, if-condition
>
> ```python
> @scan_pass
> def two_sided(out: KView[float], x: float, bottom: float, top: float, grid_info: GridInfo) -> float:
>     level = index(K)
>     if level == K(0):
>         return bottom
>     elif level == K(grid_info.nz - 1):
>         return top
>     else:
>         return 0.5 * out[-1] + x
>
> scan(two_sided, init=0.0)(x, bottom, top, grid_info)  # init never read
> ```
>
> - Advantages:
>   - more flexible and easier to understand
> - Disadvantages:
>   - harder to check correctness
>   - the init value is not used
>   - needs a way to access the index inside the operator (see below)
>   - every level evaluates the branches, unless the lowering splits the loop
>     per region (see the table)

Note, from the frontend perspective: if we don't want the user to need to
keep track of the level they are on, then the init value has
meaning when the scan is inclusive (meaning output of the scan pass is the
output of the scan operator on the first level(s)).

#### What each variant needs

| Option | F | T | D | L |
| --- | --- | --- | --- | --- |
| 1 `init` | as the exclusive scan in "Inclusive vs. exclusive", plus a runtime init (Option 4 of "Call form of the scan and runtime init") | as the exclusive scan | as the exclusive scan; `range=` for the pass's sub-range. Two-sided: `concat_where` + `interior(Koff[-1])` outside (composition.1), or `end=` (A1.4) | as the exclusive scan |
| `end=` (proposed in A1.4, not decided) | `end=` keyword at the call | as the exclusive `init`, one level | written on the last level the scan visits; the pass runs between the init levels and it | write the level after the loop |
| 2 `if`-condition | index access (one of the two options below); `if` on index conditions; `init` optional | index type `Index[K]`, end anchor | guard-refined extents (`out[-1]` under `level != K(0)`) | the k-loop must be split into one branch-free loop per region of the index conditions (level 0, interior, last level), as GridTools intervals do; this must be guaranteed, not an optional optimization, else every interior level evaluates the boundary branches (A2 today) |

### Index access

**Decision (25 Nov):** Option 2, the `index` builtin. `fold` stays independent of
the index access.

Used as a condition (`level == K(0)`, boundary conditions) or as a value (B2,
shown here):

```python
def argmin(x: Column) -> int:
    best, k_best = np.inf, 0
    for k in range(x.size):
        if x[k] < best:
            best, k_best = x[k], k
    return k_best
```

#### Option 2 (chosen): `index` builtin:

```python
@field_operator  # the binop of a reduce
def smaller(a: tuple[float, Index[K]], b: tuple[float, Index[K]]) -> tuple[float, Index[K]]:
    return a if a[0] <= b[0] else b

@field_operator
def argmin(x: IKField) -> gtx.Field[gtx.Dims[IDim], Index[K]]:
    # GTIR already has `index(dim)` (used by the concat_where transformation)
    _, k_best = reduce(smaller, (x, index(K)), range=(K, x.domain[K].start, x.domain[K].stop))
    return k_best
```

Inside a scan pass it is read the same way: `level = index(K)`.

- Advantages:
  - signature and call match
  - also usable in field operator bodies
  - GTIR already has `index(dim)`
- Disadvantages:
  - a new frontend builtin
  - the level is not visible in the signature
  - the builtin yields a field over `K` that has to be read at the current
    level inside the scan

#### Option 1: `index_var` parameter:

> [!note]- Not chosen: Option 1, index_var parameter
>
> ```python
> @scan_operator(fold=True, index_var="level", init=(np.inf, K(0)))
> def argmin(state: tuple[float, Index[K]], level: Index[K], x: float) -> tuple[float, Index[K]]:
>     best, k_best = state
>     if x < best:
>         return x, level
>     return best, k_best
> ```
>
> - Advantages:
>   - the level is a typed parameter, visible in the signature
>   - no new builtin
> - Disadvantages:
>   - the parameter is not passed at the call, so signature and call differ
>   - a string in the decorator names the parameter, with no static link
>   - only available in scan passes, not in `reduce`

#### The index type `Index[K]`

Both options need the same index type, `Index[K]` in
[gt4py#2899][gt4py/dims/1] (open):

- literals: `K(0)` (BCs, B2)
- comparison: `level == K(0)`, `level < K(2)` (A1.1)
- `±const` arithmetic: `level == K(grid_info.nz - 2)` (C1)
- last level: `K(grid_info.nz - 1)`, or `K.stop - 1` (proposed here, not
  in gt4py#2899: `K.stop` is the stop of the scan range)
- from an `int32` field: `level == k_start`, `k_start` per column (C3);
  `index(K) < depth` (B4)
- as carry and output type: `(best, k_best)` (B2)

Open: whether an index compares directly with an `int32` (B4, C3) or needs
`K(...)`, and whether `range=`, whose bounds are integers, accepts indices.

#### What each variant needs

| Option | F | T | L |
| --- | --- | --- | --- |
| 1 `index_var` | decorator keyword, parameter removed from the call signature | index type `Index[K]` (list above) | as Option 2, the parameter is bound to GTIR `index(K)` |
| 2 `index` | `index(dim)` in scan passes and field operator bodies | index type `Index[K]` (list above) | GTIR `index(dim)` (an integer field over `dim`), read at the current level inside the scan |

#### The index in folds (B2–B4)

In the folds B2–B4 (see "`reduce` and `fold` (B1–B4)" under Reductions) the
index is a *value* stored in the carry and returned, not only a condition. Both
index options provide an `Index[K]`-typed value in a `fold=True` scan; only the builtin
also works in `reduce`. The builtin is preferred because:

- a fold has no per-level output, so the index is just another K-bearing
  input of the pass; a decorator keyword that takes over a parameter adds
  nothing;
- `index(K)` is also needed in field operators (`concat_where` regions,
  `Index[K]`-valued fields from `int32` as in C3), so one builtin covers all uses.

### Carry and output

**Decision:** Option 3. Let's take the jax scan. It is compatible and easy. Might add a little boilerplate (we should investigate this), but this could be solved when needed.

**Refinement (11 Dec):** the pair return is opt-in, `scan(..., split_carry=True)`.
The default, `split_carry=False`, keeps today's single return (carry == out).
With `split_carry=True` the scan is `jax.lax.scan`: the pass returns
`(carry, out)` and the call returns `(final carry, stacked outputs)`.
The examples in this document use this form (A3).

#### Option 3 (chosen): JAX style, `(carry, out)` return

Exactly `jax.lax.scan` (`jax/_src/lax/control_flow/loops.py`):

- the pass is `f: (c, a) -> (c, b)` and *always* returns both, as a plain
  tuple: the new carry and the per-level output;
- `b` may be any pytree, including `None` when nothing is emitted per level;
  carry == out is `return c, c`;
- the call returns `(final carry, stacked outputs)`, so the final carry comes
  back without the `last-level slice` workaround.

```python
@field_operator
def fall(qn_above: float, q: float, sink: float, dt: float) -> tuple[float, float]:
    qn = (q + sink * qn_above) / (1.0 + sink)
    return qn, (qn - q) / dt  # (carry, out)

qn_final, tend = scan(fall, init=0.0, split_carry=True)(q, sink, dt)  # final carry, stacked per-level outputs
```

- Advantages:
  - output and carry are explicit in the signature; the pair return type
    names both
  - identical to `jax.lax.scan`, the compatibility target, so ports are
    mechanical
  - the init is one part, the carry seed; the final carry is returned, which
    could cover the B reductions (`out = None`) without a separate mechanism
    (not used here: a fold is written `fold=True`, see "`reduce` and `fold`
    (B1–B4)")
- Disadvantages:
  - an output that is read back (every A1 recurrence) is returned twice, or
    the carry holds a `KView` of it again: two mechanisms for one thing
  - every scan pays the pair syntax, including the common case carry == out
    (today's passes would all become `return x, x`); avoided by the opt-in

#### Option 1: Today's tuple carry, every slot emitted

> [!note]- Not chosen: Option 1, today's tuple carry
>
> ```python
> @scan_operator(init=(0.0, 0.0))
> def _fall(state: tuple[float, float], q: float, sink: float, dt: float) -> tuple[float, float]:
>     _, qn_above = state
>     qn = (q + sink * qn_above) / (1.0 + sink)
>     return (qn - q) / dt, qn
>
> tend, _ = _fall(q, sink, dt)  # the wrapper discards the carry-only slot
> ```
>
> - Advantages:
>   - nothing new
> - Disadvantages:
>   - non-output slots are materialized or sliced away (`discarded carry`,
>     `pass-through carry`, `last-level slice`); the discard is wrapper
>     boilerplate (`_icon_graupel_scan` unpacks a 28-tuple to keep 11)
>   - "not materialized" can only be inferred from the wrapper discarding
>     slots, which requires the scan and its consumer to be visible together
>     (within one field operator today)

#### Option 2: By type (current draft)

> [!note]- Not chosen: Option 2, by type
>
> `KView[T, m]` slots are outputs, and their last `m` levels are the carry;
> plain slots are carry-only. A2: `state: tuple[KView[float], bool]`.
>
> - Advantages:
>   - no extra syntax: the annotation already separates the two
>   - each slot gets the right init: exclusive for output slots, inclusive for
>     carry-only slots
> - Disadvantages:
>   - an output slot that is never read back still needs a `KView`
>   - the output type is derived from the carry type, not visible in the
>     signature

#### Option 4: `project=` — a lambda filters the carry

> [!note]- Not chosen: Option 4, project lambda
>
> The pass keeps today's shape (one tuple, fully carried); a projection given on
> the decorator picks what leaves the scan, per level:
>
> ```python
> @scan_operator(init=(0.0, 0.0), project=lambda tend, qn: tend)
> def fall(state: tuple[float, float], q: float, sink: float, dt: float) -> tuple[float, float]:
>     _, qn_above = state
>     qn = (q + sink * qn_above) / (1.0 + sink)
>     return (qn - q) / dt, qn
>
> tend = fall(q, sink, dt)  # only project(*carry) comes back
> ```
>
> - Advantages:
>   - the common case is untouched: no `project` means identity, today's
>     semantics
>   - the discard moves from every call site into the one definition, and the
>     lambda's parameter names label the slots of an otherwise positional carry
> - Disadvantages:
>   - the projection must stay a pure slot selection for "non-output slots not
>     materialized" to be checkable (a general lambda smuggles in a
>     post-processing stage)
>   - the call result's type comes from the lambda, not from the pass's return
>     annotation

#### What each variant needs

| Option | F | T | L |
| --- | --- | --- | --- |
| 1 tuple carry | nothing (today) | – | – |
| 2 by type | – | output type = the carry's `KView` slots; per-slot init form | carry-only slots stay in registers or k-caches, never materialized; output slots flushed |
| 3 `(carry, out)` | pair return, a plain tuple; `split_carry=True` at the call | return type is the pair `(c, b)`; the call's type is `(c, stacked b)` | as Option 2 |
| 4 `project=` | decorator keyword taking a slot-selection lambda | output type = the projected slots | as Option 2 |

Open, from the discussion of 11 Dec:

- Spelling: a flag, `scan(split_carry=True)`, or a second builtin, `scan2()`.
- jax returns the final carry from the scan. This could also express
  reductions:
  - for: dace has a notion of state, so scans and reductions could share one
    representation, an output that is never read is removed from the loop, and
    fusing a scan with a reduction could be simple;
  - against: to use associativity ("reduction trees") the reduction pattern
    has to be recognized again, and a scan has a direction, which can only be
    dropped by deducing associativity. This doesn't feel right.
- `split_carry=True` together with an exclusive init is undefined. The init
  seeds the carry; nothing says what is written on the first `m` levels of
  `out`, where the pass does not run. The examples with `split_carry=True`
  (A2, A3, "Carried values that are not outputs") use a plain carry and are
  inclusive; where they read the previous output, they carry `out` a second
  time instead of using a `KView` carry.

Sketches from the discussion (as written then, with `axis=`; now `range=`):

```
@scan_operator(axis=KDim, forward=True, init=(0.0, 0.0))
def _fall(state: tuple[float, float], q: float, sink: float, dt: float) -> tuple[float, float]:
    _, qn_above = state
    qn = (q + sink * qn_above) / (1.0 + sink)
    return (qn - q) / dt, qn

result, _ = _fall(...)
```

```
def wrapper(*args):
    actual_scan_pass(*args), ()
    
def _fall(state: float, q: float, sink: float, dt: float) -> tuple[float, float]:
    qn_above = state
    qn = (q + sink * qn_above) / (1.0 + sink)
    return qn, qn
    
result = (scan(_fall(...), axis=KDim, forward=True, init=(0.0, 0.0), split_carry=True)-q)/dt

scan(split_carry=True)
scan2()
```

### Reductions

**Decision:** We take the jax reduce. sum etc. we can decide based on the availability of generics. Reinvestigate neighbor sum, it should have the same syntax.

Open: the init. `jax.lax.reduce(operand, init_values, computation, dimensions)`
takes init values, the identity of the computation; the `reduce` below takes
none. Whether `reduce` gets an `init` is not decided.

#### `reduce` and `fold` (B1–B4)

B1–B4 return one value per column and nothing per level. Three ways to write
them:

- `gtx.sum`, `gtx.max` over `K` for fixed-op reductions (B1): no scan. They
  take the `range=` of `reduce`: `gtx.sum(x, range=(K, 0, grid_info.nz))`.
- `reduce` with an associative `binop` over a field or a tuple of fields (see
  "Frontend") for the rest. B2 (argmin) reduces the pair `(x, index(K))` and
  keeps the pair with the smaller value:

  ```python
  @field_operator
  def smaller(a: tuple[float, Index[K]], b: tuple[float, Index[K]]) -> tuple[float, Index[K]]:
      return a if a[0] <= b[0] else b

  best, k_best = reduce(smaller, (x, index(K)), range=(K, 0, grid_info.nz))
  ```

  B3 (first hit) reduces `(p, h)` and keeps the first pair whose `p` is set,
  without the early exit; B4 (masked depth) is a sum of
  `where(index(K) < depth, w, 0.0)`.
- A fold, i.e. a scan that writes no level: B2 (argmin, the index in the
  carry), B3 (first hit, the
  index is the result; `exit_condition` for early exit), B4 (masked depth, a
  count in the carry). The carry is plain (inclusive, init = identity) and its
  final value is returned K-less. This is `functools.reduce`, or
  `jax.lax.scan` with the per-level output dropped. It stays next to `reduce`,
  for an operation that is not associative and for an early exit:
  `exit_condition=True` (B3) makes the first element the pass returns a flag,
  and the scan stops at the first level where it is true.

  This document writes a fold as a keyword of `scan`, `fold=True` (B3):
  `scan(scan_pass, init=..., fold=True, exit_condition=True)(inputs)`. gt4py
  has neither `fold` nor `exit_condition` today. Alternatives:

  - a second builtin, `fold(scan_pass, init=...)(inputs)`;
  - `split_carry=True` with `out = None`, the returned final carry being the
    result (Option 3 of "Carry and output").

#### Frontend

```python
reduce(binop, field_or_tuple, range) -> FieldOf1DLess | NestedTuple[FieldOf1DLess]
```

- `binop`: a `@field_operator` on two elements (scalars, or tuples of scalars
  for a tuple of fields) that returns one element, by the rule in "Names" for
  a function on plain scalars. It is associative.
- No `init`: open, see the decision above.
- Vertical: always requires a range specification, otherwise we would need
  forward domain propagation, and even then it is bad design to keep the range
  undefined. The range is an argument, not a slice, in the form of the scan:
  `range=(K, start, stop)`.
- Local: the opposite. In the majority of cases you don't care, and the max
  number of neighbors is a detail of a concrete mesh that the discretization
  rarely cares about. A `range` feels strange there: we would skip
  neighbors, and the length of the dimension is an implementation detail.

#### Slicing fields in the DSL (insight)

- most of the operators use only local data or a fixed set of neighbor data as input for every point in the output domain. In these cases, different input domains only affect the amount of computation to do, but they do not affect the actual computed values. For these operations, slicing fields in the DSL is basically a user-prescribed optimization, which is a responsibility of the DSL (via domain extent analysis).
- there are operations where the extent of the input data is not fixed, but part of the specification of the operation. The main examples of these operations are the accumulation of values gathered by traversing a field domain in a certain way. In this case, the operation requires a domain because it is not fully defined without it, so these DSL definitions accept a domain. By allowing only domains in these DSL operations and not as a general slicing mechanism (which would also be an option for these operations), we discourage the user-prescribed optimization use case while we still allow domain-sensitive operations.

#### GTIR

Frontend and backend might look different. On GTIR it might be useful to be
able to express how things are executed, e.g. a reduce combined with a map:

```
reduce(op, axis)(field1, field2) <-> reduce(op, axis)(as_fieldop(make_tuple(field1, field2)))
```

#### Open questions

Do we need to discuss data dims?
- Do we need to be able to specify the range in the dimension we reduce over? If so we need to decide on a syntax? Slicing like in numpy or passing a range argument?
- Reducing over everything would need forward domain analysis. In a first step we can just use explicit ranges. Let's look at what patterns we actually have.
- What operations are allowed in the reduce?
  Associativity: There might be an example in icon4py which needs a non associative one
- What axis can we reduce over. Should the range be included in the builtin? Otherwise we need slicing?
  Hannes: Let's discuss vertical & local first.
  ~Proposal (Till): Design the gtir builtin with horizontal and vertical in mind~
  Reducing over multiple dimensions requires associativity. It doesn't make sense to have order in multiple dimensions.
- Proposal: Let's discuss vertical, horizontal, local, figure out frontend and gtir, set a boundary in the implementation on what we want first. Start discussion on vertical dim.

### `KView` inputs

Status: proposed, not decided.

#### What depends on the decision (inputs and carry)

| Decision | Depends on `KView`? | How |
| --- | --- | --- |
| Call form | partly | the form stands; a decorator for the pass is only needed for `KView` parameters; with a `KView` carry the variant and `m` are fixed by the pass, not at the call |
| Range | no | |
| Inclusive vs. exclusive | yes | the proposed selector is the carry annotation; without it a keyword or a second builtin |
| Slicing fields at K levels | partly | `x[K(0)]` is needed anyway; range slices only for `KView[T, m]`, `m > 1` |
| Boundary conditions | through the selector | the init form needs the exclusive scan, not `KView`: a plain carry does for one level of history. The example in "Boundary conditions" is written with a `KView` carry |
| Index access | no | |
| Carry and output | interacts | with `(carry, out)` the carry is explicit, so a `KView` carry is a second mechanism; `split_carry=True` with an exclusive init is undefined |
| Reductions | one link | the window `x[0:m]` (D1) must share its syntax with neighbour reductions |

To take into account:

- Inputs and carry can be decided separately. Inputs are mostly frontend
  work: a GTIR scan pass already receives iterators, the lowering only derefs
  them. The carry (`m > 1`) and the exclusive init need new lowering and types.
- 12 of the 25 patterns rely on `KView` (classification table).
- Without `KView` inputs, `pre-shift` stays; its cost has not been measured.
- In gt4py, `index`, the runtime init, `split_carry` and `KView` inputs all
  change `_lower_scan`: the order of merging matters.
- Half offsets (A1.2) are blocked on staggering either way.

#### Syntax

```python
@scan_pass
def some_pass(out: KView[float], x: KView[float], c: float, mask: KView[bool]) -> float:
    x[0]       # current level
    x[-1]      # previous level
    x[1]       # lookahead
    x[0:m]     # levels k .. k+m-1 as a local dimension, to be reduced (D1)
    x[-1/2]    # staggered neighbour (A1.2)
    c          # plain annotation: current level only, read bare; also K-less inputs
```

#### What it needs

| Variant | F | T | D | L |
| --- | --- | --- | --- | --- |
| `KView` inputs | `KView[T]` annotation, literal-offset subscripts (`x[-1]`, `x[1]`), slices (`x[0:m]`) | `KView[T]`, static-offset `__getitem__`, an input annotated `T` is read bare at the current level, K-less inputs likewise, window slices over a local dimension | per-input extents, guard-refined, checked against the range (no implicit shrinking) | k-caches (GTFN), pre-shifted leaves (JAX), shifted views (embedded); half offsets blocked on staggering |

### `KView` carry

Status: proposed, not decided.

```python
def some_pass(carry: KView[float, m], ...) -> float  # carry[-1..-m] forward, carry[1..m] backward; carry[0] unreadable
```

- `KView[T, m]`: the pass may read the last `m` written levels (`carry[-1]` is
  the value returned one level ago, the return value is the implicit
  `carry[0]`).
- the init is *written* as the first `m` levels of the range; the pass runs on
  the rest (composition.2/4, A1.1).
- plain carry (`state: float`, C2): init is the carry before the first level,
  not written (today's semantics).
- tuple carry mixes both (A2); non-output slots never materialized.
- `fold=True`: nothing written, final carry returned K-less (B2, B3).

Open: what a `KView` carry means for the first level.

- (a) It always makes the scan exclusive: the init is written, and the pass
  starts after it.
- (b) It is exclusive only if an init is given. Without one the pass runs on
  every level and guards its reads of `out[-1]`.

The "with the init" examples and "Inclusive vs. exclusive" assume (a). The
if-condition examples assume (b), but still give an init, which
[gt4py#3066][gt4py/scan/2] requires.

Open: `m` is both the history depth and the number of init levels. C1
declares `m = 2` for the init, but reads only `out[-1]`.

#### Init and the level count `m`

Proposed rules: the init is checked against `m`, never used to deduce it.

1. `m` comes from `KView[T, m]`; a missing count means `m = 1`.
2. The init supplies exactly `m` levels per slot, else a type error: scalar or
   K-less field (broadcast) -> 1; tuple of `m`; K-slice of static length `m`
   (see "Slicing fields at K levels").
3. A slice with runtime bounds (`x[K(k0):K(k0 + 2)]`) has no static length and
   is rejected; a tuple of single levels is written instead:

   ```python
   init=(x[K(k0)], x[K(k0 + 1)])                # m = 2
   init=tuple(x[K(k0 + i)] for i in range(10))  # larger m: comprehension, unrolled at compile time
   ```

#### Option 1: Type parameter `KView[T, m]`:

```python
@scan_pass
def recurrence(state: tuple[KView[float, 2], KView[float, 2]], x: float, y: float):
    u, v = state
    return x - 0.5 * u[-1] * v[-1], y + u[-2] * v[-1]

scan(recurrence, init=(x[K(0):K(2)], y[K(0):K(2)]))(x, y)
```

- Advantages:
  - the count sits next to the `u[-2]` reads it permits
  - the init is checked against it (`m` levels)
  - different depth per tuple slot is expressible
- Disadvantages:
  - a type with a value parameter
  - the carry annotation differs from the input annotation

#### Option 2: Scan argument `history=m` (havogt §4.6, there a decorator argument):

```python
@scan_pass
def recurrence(state: tuple[KView[float], KView[float]], x: float, y: float):
    u, v = state
    return x - 0.5 * u[-1] * v[-1], y + u[-2] * v[-1]

scan(recurrence, history=2, init=(x[K(0):K(2)], y[K(0):K(2)]))(x, y)
```

- Advantages:
  - the count sits next to `range` and `forward`
  - carry and input annotations look the same
- Disadvantages:
  - one depth for the whole carry
  - the reads the pass may do are not visible in the signature

#### Option 3: Explicit tuple carry (today's delay line):

```python
@scan_operator(init=(0.0, 0.0, 0.0, 0.0))
def recurrence(state: tuple[float, float, float, float], x: float, y: float):
    u_km1, u_km2, v_km1, _ = state
    u = x - 0.5 * u_km1 * v_km1
    v = y + u_km2 * v_km1
    return u, u_km1, v, v_km1  # shift by hand; first two levels need a level check (left out)
```

- Advantages:
  - no new feature
- Disadvantages:
  - the shift is user code
  - the delay slots are emitted or discarded (`discarded carry`)
  - inclusive init, so the first `m` levels need an `if` on the index

Options 1 and 2 have the same semantics and both desugar to Option 3.

#### Carried values that are not outputs

Examples where a value must be carried that is not a previous output level,
i.e. not covered by the `KView` carry (see "Carry and output"). Both carry
`out` a second time (`out_km1`) instead of reading it through a `KView` carry:
what an exclusive init writes to `out` under `split_carry=True` is open.

```python
# A2 latch: the flag is state, never an output ([icon4py/muphys/2])
@field_operator
def activated(carry: tuple[bool, float], x: float, mask: bool):
    active, out_km1 = carry
    active = active or mask
    out = out_km1 + x if active else out_km1
    return (active, out), out  # (carry, out)

_, out = scan(activated, init=(False, 0.0), split_carry=True)(x, mask)


# a per-level value needed at the next level, too expensive to recompute and not an output
# (ICON graupel: the fall speed `zvzr` computed at level k for level k+1, gscp_graupel.f90:1406)
@field_operator
def with_cached(carry: tuple[float, float], x: float):
    v_km1, out_km1 = carry
    v = expensive(x)  # placeholder for the costly per-level expression
    out = out_km1 + v_km1 * x
    return (v, out), out  # (carry, out)

_, out = scan(with_cached, init=(0.0, 0.0), split_carry=True)(x)
```

Further cases: the muphys `_precip_and_t` carry, fluxes and fall speeds per
species next to the outputs [icon4py/muphys/1]; B2–B4 folds, where the whole
carry is non-output (`(best, k_best)`). The level counter is covered by the
index builtin. See also the Fortran forms in
[[personal/tehrengruber/scan-design/scan-discussion|scan discussion]], 30 Oct,
TODO 2.

#### What each variant needs

| Option | F | T | D | L |
| --- | --- | --- | --- | --- |
| 1 `KView[T, m]` | `KView[T, m]` annotation with an integer parameter, `out[-k]` subscripts | `KView[T, m]`, `m` static, direction-dependent offsets, `m`-level init forms | init written as the first `m` levels | `m`-tuple desugar, flush k-caches, non-output slots not materialized |
| 2 `history=m` | scan keyword | as Option 1, with one `m` for the whole carry | as Option 1 | as Option 1 |
| 3 tuple carry | nothing (today) | – | – | – |

`fold=True` and `exit_condition` (early exit, B3) are independent of the
history declaration and apply to plain carries too.

[icon4py/muphys/1]: https://github.com/C2SM/icon4py/blob/515763c3e42776c35a7751ce7173c412392dbec4/model/atmosphere/subgrid_scale_physics/muphys/src/icon4py/model/atmosphere/subgrid_scale_physics/muphys/implementations/graupel.py#L175
[icon4py/muphys/2]: https://github.com/C2SM/icon4py/blob/515763c3e42776c35a7751ce7173c412392dbec4/model/atmosphere/subgrid_scale_physics/muphys/src/icon4py/model/atmosphere/subgrid_scale_physics/muphys/implementations/graupel.py#L64
[gt4py/scan/1]: https://github.com/GridTools/gt4py/pull/3065
[gt4py/scan/2]: https://github.com/GridTools/gt4py/pull/3066
[gt4py/scan/3]: https://github.com/GridTools/gt4py/pull/3067
[gt4py/scan/4]: https://github.com/GridTools/gt4py/pull/3129
[gt4py/dims/1]: https://github.com/GridTools/gt4py/pull/2899
