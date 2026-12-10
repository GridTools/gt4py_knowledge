---
title: Redesign of the vertical scan in gt4py.next
author: sf-n, tehrengruber
tags:
  - scan
  - vertical
  - frontend
  - fusion
  - migration
  - workarounds
created: 2026-10-20
status: draft
---

> How the patterns of the
> [[personal/tehrengruber/scan-design/scan-patterns|pattern catalog]] can be
> expressed in gt4py. Reference labels are those of the catalog's
> [[personal/tehrengruber/scan-design/scan-patterns#references|references]].

## Representability with today's `scan_operator`

Each catalog example, classified: can today's **`gt4py.next`**
(`scan_operator` + field operators + program-level code — *not*
`gt4py.cartesian`) express it, with which workarounds, at what cost.

Verdicts:

| Verdict          | Meaning                                                                 |
| ---------------- | ----------------------------------------------------------------------- |
| ✓                | expressible cleanly                                                     |
| ✓ (fold)         | clean only because the boundary row folds *algebraically* into the init |
| poor readability | expressible; the workarounds hurt readability only                      |
| poor performance | expressible cleanly; the execution wastes work                          |
| ✗                | not expressible                                                         |
Opinions:
not ok: We have to solve this, before writing code that way.
temporarily: Doesn't need to be solved right away.
ok: We can use the workaround for now and let users use it. 

Workaround / blocker labels (each is a row of the
[workarounds table](#cross-cutting-workarounds)):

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

Classification:

| Ex            | Pattern                       | Verdict                        | Workarounds / blocker                                                                                                                                  |
| ------------- | ----------------------------- | ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A1.1          | A1, order 2, coupled          | poor readability               | [`delay line`](#delay-line) ×2, [`level counter`](#level-counter)                                                                                      |
| A1.2          | A1 staggered ($n \to n+1$)    | poor readability               | [`level counter`](#level-counter), [`pass-through carry`](#pass-through-carry), [`outside the DSL`](#outside-the-dsl)                                  |
| A1.3          | A1 staggered, integer indices | poor readability               | [`level counter`](#level-counter), [`pass-through carry`](#pass-through-carry), [`outside the DSL`](#outside-the-dsl)                                  |
| A1.4          | A1 + neighbour inputs         | poor readability & performance | [`delay line`](#delay-line), [`pre-shift`](#pre-shift)                                                                                                 |
| A2            | A2 latch                      | poor performance               | — (both branches evaluated at every level: no work skipping)                                                                                           |
| A3            | A3 carry-only state           | poor readability & performance | [`discarded carry`](#discarded-carry) (the slot is emitted and materialized unless the backend elides it)                                              |
| B1            | B1 reduction                  | poor readability & performance | [`last-level slice`](#last-level-slice)                                                                                                                |
| B2            | B2 arg-reduction              | poor readability & performance | [`level counter`](#level-counter), [`pass-through carry`](#pass-through-carry), [`last-level slice`](#last-level-slice)                                |
| B3            | B3 first hit                  | poor readability & performance | [`last-level slice`](#last-level-slice)                                                                                                                |
| B4            | B4 masked depth               | poor readability & performance | [`level counter`](#level-counter), [`last-level slice`](#last-level-slice)                                                                             |
| C1            | C1 four regions               | poor readability               | [`level counter`](#level-counter), [`column length`](#column-length) (stride-2 back-substitution: + a handover field → poor readability & performance) |
| C2            | C2 field seed                 | poor readability & performance | [`seed input`](#seed-input), [`broadcast`](#broadcast)                                                                                                 |
| C3            | C3 data-dependent start       | poor readability & performance | [`level counter`](#level-counter), [`broadcast`](#broadcast)                                                                                           |
| D1            | D1 window + state             | poor readability & performance | [`delay line`](#delay-line) ×M                                                                                                                          |
| E1            | E1 dense data dim             | ✗                              | [`no: data dimension`](#no-data-dimension)                                                                                                             |
| composition.1 | tridiagonal forward sweep     | poor readability & performance | [`seed input`](#seed-input), [`pre-shift`](#pre-shift), [`column length`](#column-length), [`level counter`](#level-counter)                           |
| composition.2 | back substitution             | ✓ (fold)                       | —                                                                                                                                                      |
| composition.3 | B1 → pointwise broadcast      | poor readability & performance | [`last-level slice`](#last-level-slice), [`outside the DSL`](#outside-the-dsl)                                                                         |
| composition.4 | independent recurrences × N   | poor readability & performance | [`manual fusion`](#manual-fusion), [`discarded carry`](#discarded-carry) ×13 (unfused: shared work recomputed, one pass per scan)                      |
| composition.5 | A1 → B1, one pass             | poor readability & performance | [`pass-through carry`](#pass-through-carry), [`last-level slice`](#last-level-slice), [`manual fusion`](#manual-fusion)                                |
| composition.6 | horizontal producer → scan    | ✓                              | — (unfused: the intermediate materializes)                                                                                                             |
| X1            | X1 melting double loop        | ✗                              | [`no: scatter`](#no-scatter)                                                                                                                           |
| X2            | X2 `while` over table         | poor readability & performance | [`compile-time unroll`](#compile-time-unroll) (all bins evaluated) or [`outside the DSL`](#outside-the-dsl)                                            |
| X3            | X3 bounded window             | poor readability & performance | [`compile-time unroll`](#compile-time-unroll) ×M (field op) or [`delay line`](#delay-line) ×M                                                           |



Each example below gives the numpy reference and a sketch in the decided form:
the jax-style `scan(f, forward=, axis=, init=)(inputs)` whose pass always
returns `(carry, out)` (see "Should we split out and carry?" and the 08.12
decision in [[personal/tehrengruber/scan-design/scan-discussion|the
discussion]]). Where the decided form has no feature for something yet (index
access, lookahead, early exit, data-dependent ranges), the sketch spells out
the workaround it falls back to. A3 additionally shows today's
`scan_operator`, for the discarded-carry contrast.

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

# decided form (jax style): history and level index live in the carry, by hand
def _recurrence(state, x, y):
    u_km1, u_km2, v_km1, k = state
    u, v = (x, y) if k < 2 else (x - 0.5 * u_km1 * v_km1, y + u_km2 * v_km1)
    return (u, u_km1, v, k + 1), (u, v)

_, (u, v) = scan(_recurrence, forward=True, axis=(KDim, (0, nlev)), init=(0.0, 0.0, 0.0, 0))(x, y)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#a1|A1.2]]

```python
# example A1.2 — pseudo-numpy: half indices mark the interface (staggered) grid
p[-1/2] = 0.0
for k in range(n):
    p[k + 1/2] = p[k - 1/2] + rho[k] * g * dz[k]
    
# decided form (jax style); p lives on the interface grid (k + 1/2) — output
# staggering is not part of the decided form
def _hydrostatic(p_below, rho, dz):
    p = p_below + rho * g * dz
    return p, p

_, p = scan(_hydrostatic, forward=True, axis=(KDim, (0, nlev)), init=0.0)(rho, dz)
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
    
# decided form (jax style): the carry is the seed, out holds the n summed
# levels; the extra first output level (the seed itself) must be written
# outside the scan — the n inputs -> n + 1 outputs domain question is open
def _inclusive(s, w):
    s = s + w
    return s, s

_, out_tail = scan(_inclusive, forward=True, axis=(KDim, (0, n)), init=seed)(w)
# out = [seed, *out_tail]: writing the seed level is left to the caller
```

#### [[personal/tehrengruber/scan-design/scan-patterns#a1|A1.4]]

```python
# example A1.4
def neighbour_inputs(y: Column) -> Column:
    out = np.zeros_like(y)
    for k in range(1, y.size - 1):  # the lookahead shrinks the output range by one level
        out[k] = 0.5 * out[k-1] + y[k + 1]
    return out

# decided form (jax style): the lookahead becomes a pre-shifted input at the
# call site (`pre-shift`), the boundary levels a counter branch
def _neighbour(state, y_kp1, nlev):
    out_km1, k = state
    out = 0.0 if k == 0 or k == nlev - 1 else 0.5 * out_km1 + y_kp1
    return (out, k + 1), out

_, out = scan(_neighbour, forward=True, axis=(KDim, (0, nlev)), init=(0.0, 0))(y(K + 1), nlev)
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

# decided form (jax style): the latch is a carry slot; out[-1] = 0 makes the
# first level fall out of the body
def _activated(state, q, mask):
    active, out_km1 = state
    active = active | mask
    out = 0.5 * (out_km1 + q) if active else q
    return (active, out), out

_, out = scan(_activated, forward=True, axis=(KDim, (0, nlev)), init=(False, 0.0))(q, mask)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#a3|A3]]

```python
# example A3
def fall(q: Column, sink: Column, dt: float) -> Column:
    tend = np.empty_like(q)
    qn_above = 0.0                  # carried, never emitted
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
def _fall(qn_above, q, sink, dt):
    qn = (q + sink * qn_above) / (1.0 + sink)
    return qn, (qn - q) / dt

_, tend = scan(_fall, forward=True, axis=(KDim, (0, nlev)), init=0.0)(q, sink, dt)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#b1|B1]]

```python
# example B1
def column_sum(x: Column) -> np.float64:
    return np.sum(x)  # K removed: one value per column

gtx.sum(x, axis=K)  # decision: take the jax reduce

# or as a jax-style scan: no per-level output, the final carry is the value
def _sum(s, x):
    return s + x, None

total, _ = scan(_sum, forward=True, axis=(KDim, (0, nlev)), init=0.0)(x)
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
    
# decided form (jax style): the fold is a scan with no per-level output; the
# level index is a carried counter
def _argmin(state, x):
    best, k_best, k = state
    best, k_best = (x, k) if x < best else (best, k_best)
    return (best, k_best, k + 1), None

@field_operator
def argmin_gather(x: Field, z: Field, q: Field) -> Field:
    (best, k_best, _), _ = scan(_argmin, forward=True, axis=(KDim, (0, nlev)), init=(np.inf, 0, 0))(x)
    return concat_where(x.domain[K] < k_best, minimum(q, z[k_best]), q)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#b3|B3]]

```python
# example B3
def first_hit(h: Column, p: Mask, fill: float) -> np.float64:
    for k in range(h.size):  # reversed(range(...)) -> last hit
        if p[k]:
            return np.float64(h[k])
    return np.float64(fill)

# decided form (jax style): a latch instead of an exit — the decided form has
# no early exit, the column is always traversed
def _first_hit(state, h, p):
    found, val = state
    val = h if (p and not found) else val
    return (found or p, val), None

(_, val), _ = scan(_first_hit, forward=True, axis=(KDim, (0, nlev)), init=(False, fill))(h, p)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#b4|B4]]

```python
# example B4
def masked_sum(w: Column, depth: int) -> np.float64:  # depth: per-column, runtime
    s = np.float64(0.0)
    for k in range(depth):  # data-dependent trip count
        s = s + w[k]
    return s

# decided form (jax style): the data-dependent trip count becomes a mask on a
# carried counter; the column is always traversed
def _masked_sum(state, w, depth):
    s, k = state
    return (s + (w if k < depth else 0.0), k + 1), None

(s, _), _ = scan(_masked_sum, forward=True, axis=(KDim, (0, nlev)), init=(0.0, 0))(w, depth)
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

# decided form (jax style): regions as counter branches — every level
# evaluates all of them (no guaranteed loop split in the decided form)
def _regions(state, x, nz):
    out_km1, k = state
    if k < 2:
        out = x
    elif k == nz - 2:
        out = out_km1 - x
    elif k == nz - 1:
        out = out_km1 + x
    else:
        out = 0.5 * out_km1 + x
    return (out, k + 1), out

_, out = scan(_regions, forward=True, axis=(KDim, (0, nlev)), init=(0.0, 0))(x, nz)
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

# decided form (jax style): the data seed is the init, carry == out
def _seeded(p, dz_rho_g):
    p = p * exp(dz_rho_g)
    return p, p

_, out = scan(_seeded, forward=True, axis=(KDim, (0, nlev)), init=p_surface)(dz_rho_g)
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

# decided form (jax style): the data-dependent start becomes a branch on a
# carried counter; the whole column is traversed (zeros before k_start), no
# data-dependent range
def _start_at(state, x, k_start, seed):
    out_km1, k = state
    out = seed if k == k_start else (0.5 * out_km1 + x if k > k_start else 0.0)
    return (out, k + 1), out

_, out = scan(_start_at, forward=True, axis=(KDim, (0, nlev)), init=(0.0, 0))(x, k_start, seed)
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

# decided form (jax style): the lookahead window is precomputed per level at
# the call site (compile-time unroll over m_max), the scan sees one input:
# window[k] = sum(x[k : k + m_max])
def _windowed(out_km1, window):
    out = 0.5 * out_km1 + window
    return out, out

_, out = scan(_windowed, forward=True, axis=(KDim, (0, n)), init=0.0)(window)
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

# decided form (jax style): the dense dimension as a tuple pytree in carry and
# inputs; the zero init makes the first level fall out of the body
def _per_component(out_km1, a, b):
    out = tuple(a_i * o + b_i for a_i, o, b_i in zip(a, out_km1, b))
    return out, out

_, out = scan(_per_component, forward=True, axis=(KDim, (0, nlev)), init=(0.0,) * N_COMPONENTS)(a, b)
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

# decided form (jax style): first/last rows as counter branches, the lookahead
# a pre-shifted input at the call site
def _forward_sweep(state, x, y_kp1, surface, nz):
    out_km1, k = state
    if k == 0:
        out = surface * x
    elif k == nz - 1:
        out = out_km1 + x  # no y[k+1] to read
    else:
        out = 0.5 * out_km1 + x * y_kp1
    return (out, k + 1), out

_, out = scan(_forward_sweep, forward=True, axis=(KDim, (0, nlev)), init=(0.0, 0))(x, y(K + 1), surface, nz)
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

# decided form (jax style): backward scan; out[-1] = f[-1] falls out of the
# body with init 0 (e[-1] * 0 + f[-1])
def _back_substitution(out_kp1, e, f):
    out = e * out_kp1 + f
    return out, out

_, out = scan(_back_substitution, forward=False, axis=(KDim, (0, nlev)), init=0.0)(e, f)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#composition|composition.3]]

```python
# example composition.3
def normalized(x: Column) -> Column:
    return x / np.sum(x)  # the column-constant broadcast back over K

x / gtx.sum(x, axis=K)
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

# decided form (jax style): the zero init makes the first level fall out
def _species(out_km1, q, rho):
    out = out_km1 * sqrt(rho) + q
    return out, out

# written per species; fusing the calls (and the shared sqrt) is the toolchain's job
_, a = scan(_species, forward=True, axis=(KDim, (0, nlev)), init=0.0)(q_a, rho)
_, b = scan(_species, forward=True, axis=(KDim, (0, nlev)), init=0.0)(q_b, rho)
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

# decided form (jax style), composed: A1 scan, then reduce over its output
def _running(out_km1, a, x):
    out = a * out_km1 + x
    return out, out

_, out = scan(_running, forward=True, axis=(KDim, (0, nlev)), init=0.0)(a, x)
peak = gtx.max(out, axis=K)  # one pass if the toolchain fuses scan and reduction

# or fused by hand: the accumulator is a second carry slot, never emitted —
# the (carry, out) split expresses it directly
def _peak(state, a, x):
    out_km1, total = state
    out = a * out_km1 + x
    return (out, maximum(total, out)), out

(_, peak), out = scan(_peak, forward=True, axis=(KDim, (0, nlev)), init=(0.0, -np.inf))(a, x)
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

# decided form (jax style): _running as in composition.5
@field_operator
def div_then_scan(flux: Field, a: Field) -> Field:
    g = flux(Ioff[1]) - flux  # horizontal-offset producer
    _, out = scan(_running, forward=True, axis=(KDim, (0, nlev)), init=0.0)(a, g)
    return out  # fuses into the scan's k-loop: columns stay independent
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


## Requirements

Sketch vocabulary in the requirement sketches below: `KView[T]` scanned input,
`KView[T, m]` carry with `m` readable previous levels, `K(n)` level literal,
`range=` output domain. (The gallery above uses the decided jax-style
`scan(f, forward=, axis=, init=)(inputs)` instead, whose pass returns
`(carry, out)`.) Related: havogt's
[[personal/havogt/scan-redesign/scan-redesign|scan redesign]] (§3.1 K-local
views, §3.3 boundaries, §4.6 `history=m`).

### Inclusive vs. exclusive

#### Definitions

#### Inclusive scan: output of the scan pass is the output of the scan operator on
  the first level(s). `init` is the carry read at the first level, never
  written (today's `scan_operator`, `jax.lax.scan`, Haskell `mapAccumL`).
  - Advantages:
    - no branch when the first level is the body applied to a neutral seed
      (`✓ (fold)` verdicts)
  - Disadvantages:
    - any other first level (`out[0] = seed`) needs an `if` on the index

#### Exclusive scan: init value is the output of the scan operator on the first
  level(s). `init` is written as the first `m` levels, the body runs on the
  rest (`KView[T, m]` carry; Haskell `scanl`, Blelloch's exclusive scan with
  the identity as init).
  - Advantages:
    - any first level without a branch
    - `init` may be an expression of the inputs at the first level
      (`2 * inp[K(0)]`)
  - Disadvantages:
    - a first level that is the body applied to a seed is restated in the init

#### Slicing fields with K literals (deducing `m` from the init)

The exclusive init needs field slices at literal levels:

- `x[K(0)]`, `f[K.slice(-1)]`: one level, a K-less field (`IField`). A `K(n)`
  literal is an absolute coordinate in the field's K domain — K domains may
  start below zero, so a negative literal is a legal coordinate, never
  "from the end". Relative positions use `K.slice(...)`, resolved against the
  field's K domain python-style: a negative offset counts from the end, so
  `f[K.slice(-1)]` is the last level.
- `x[K(0):K(2)]`, `x[K.slice(-2, None)]`: a field whose K domain has a
  *static* length (2 here).

The level count `m` of the carry is deduced in this order:

1. from the carry annotation `KView[T, m]`, if the count is written;
2. else from the init: scalar or K-less field -> 1; tuple -> its length (one
   level per element); K-slice with literal bounds -> its static length. A
   slice with runtime bounds (`x[K(k0):K(k0 + 2)]`, `k0` a scalar argument)
   has no static length and is rejected unless the annotation gives `m`;
3. if both are given they must agree, else a type error.

Needs: F: `K(n)` literals (a single K coordinate — one-level access
`x[K(0)]`, dropping the K dimension), slices whose bounds are such literals
(`x[K(0):K(2)]` — a multi-level window, keeping a K dimension of static
length), and relative `K.slice(...)` forms, all in `__getitem__` of fields. T: a K domain of static length for literal slices (a size on the
dimension, e.g. `Field[Dims[I, K[2]], T]`), so that `m` is a type-level value.
D: the slice is a sub-domain of the input, no extent beyond it.

Both are equally expressive: inclusive with body `f` and seed `s` equals
exclusive with `init=f(s, x[K(0)])`, and exclusive with `init=v` equals
inclusive with `if level == K(0): return v`. Choosing one loses nothing; the
choice decides where a first level that differs from the body is written: in
the `init` (exclusive) or in a branch of the body (inclusive). Literature and
sources: [[personal/tehrengruber/scan-design/scan-discussion|scan discussion]],
TODO 1.

Decision (25 Nov): both variants stay in the frontend for now. The carry
annotation selects the variant (`KView` carry: exclusive; plain carry:
inclusive, see "kview in the carry"). Reductions (`fold=True`, B1–B4) keep the
inclusive reading in any case: nothing is written, the init is the identity.

#### What each variant needs

F = frontend syntax, T = type system, D = domain/extent analysis, L = lowering.

| Variant   | Needs                                                                                                                                                                                                                                                       |
| --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Inclusive | F: nothing (today's semantics). T: `init` has the carry type. L: nothing. A first level that differs from the body needs index access, see "Accessing index inside the operator".                                                                            |
| Exclusive | F: field-valued `init`, K-literal slicing (`x[K(0)]`, `x[K(0):K(2)]`) with relative slicing (`f[K.slice(-1)]`), `m`-level init forms. T: `init` checked against the carry annotation, `m` levels of `T` per `KView[T, m]` slot (plain slots of a tuple carry keep the inclusive init, A2). D: the init occupies the first `m` levels of the range, the body runs on the rest; `range=`/`extend` when the output is longer than the inputs (A1.3). L: write the init levels, start the body at level `m`. |

#### Example: tridiagonal forward sweep

```python
@scan_operator(init=(0.0, 0.0))  # inclusive: neutral seed
def forward_sweep(state: tuple[float, float], a: float, b: float, c: float, d: float) -> tuple[float, float]:
    q_km1, dp_km1 = state
    norm = 1.0 / (b + a * q_km1)
    return -c * norm, (d - a * dp_km1) * norm


@scan_operator(init=(-c[K(0)] / b[K(0)], d[K(0)] / b[K(0)]))  # exclusive: first level restated
def forward_sweep(out: tuple[KView[float], KView[float]], a: float, b: float, c: float, d: float) -> tuple[float, float]:
    q, dp = out
    norm = 1.0 / (b + a * q[-1])
    return -c * norm, (d - a * dp[-1]) * norm
```

For a seeded first level see Boundary Conditions, Option 1 (exclusive) and Option 2 (inclusive) below.

### Passing runtime values to init

#### Option 1: Define scan_operator inside field_operator:

```python
@field_operator
def two_sided(x: IKField, seed: float) -> IKField:
    @scan_operator(init=seed)
    def _interior(out: KView[float], x: KView[float]) -> float:
        return 0.5 * out[-1] + x[0]

    return _interior(x, range=x.domain[K][:-1])
```

- Advantages:
  - `seed` is simply in scope, no new argument or keyword
  - the body sits next to its only use
- Disadvantages:
  - nested `def` is not supported today (closure capture and typing of
    captured variables are new frontend work)
  - the body cannot be reused in another field operator

#### Option 2: Separate decorator and pass of scan_operator:

```python
@scan_operator(axis=KDim, forward=True)  # axis/forward stay in the decorator, init moves to the call
def _interior(out: KView[float], x: KView[float]) -> float:
    return 0.5 * out[-1] + x[0]


@field_operator
def two_sided(x: IKField, seed: float, top: float) -> IKField:
    interior = _interior(x, init=seed, range=x.domain[K][:-1])  # init checked against the carry annotation
    return concat_where(x.domain[K][:-1], interior, top)


two_sided(x, seed, top)
```

A decorator default (`@scan_operator(axis=KDim, forward=True, init=0.0)`)
stays possible; the call-site `init=` overrides it.

- Advantages:
  - smallest change, `init` is already an argument of the scan in the lowering
  - the body stays reusable
  - `init` is type-checked against the carry annotation
- Disadvantages:
  - the scan parameters are split between decorator (`axis`, `forward`) and
    call (`init`, `range`)
  - the precedence of a decorator default over the call-site value has to be
    defined

#### Option 3: Pass init as String -> becomes implicit parameter of the function (Type?):

```python
@scan_operator(init="seed")
def _interior(out: KView[float], x: KView[float]) -> float:
    return 0.5 * out[-1] + x[0]


@field_operator
def two_sided(x: IKField, seed: float) -> IKField:
    return _interior(x, seed=seed, range=x.domain[K][:-1])  # type of `seed` = type of the carry
```

For a `KView[float, m]` carry with `m > 1` or a tuple carry the implicit parameter would have to be `m` levels or a tuple, which a bare name cannot express.

- Advantages:
  - the call looks like an ordinary keyword argument
  - the body names what it needs
- Disadvantages:
  - a string-typed API with no static checking
  - the type comes only from the carry annotation
  - `m`-level and tuple inits cannot be named
  - an expression parser is needed if expressions are allowed

#### Option 4: body decorator and a `scan` builtin (BC Option 1, second form):

```python
@scalar_operator  # name open, see below
def _interior(out: KView[float], x: KView[float]) -> float:
    return 0.5 * out[-1] + x[0]


@field_operator
def two_sided(x: IKField, seed: float, top: float) -> IKField:
    interior = scan(_interior, x, init=seed, axis=KDim, forward=True, range=x.domain[K][:-1])
    # same call, curried spelling:
    # interior = scan_op(x, init=seed, axis=KDim, forward=True, range=x.domain[K][:-1])(_interior)
    return concat_where(x.domain[K][:-1], interior, top) # top BC outside the scan
```

Like Option 2, but all scan arguments (`init`, `axis`, `forward`, `range`)
are passed to the builtin; the decorator carries none. The body is a plain
function.
Same shape as `jax.lax.scan(f, init, xs)`.

- Advantages:
  - all scan arguments in one place
  - the body is reusable for either direction or another axis
  - mirrors `jax.lax.scan`
- Disadvantages:
  - two new names (the body decorator, `scan`) instead of one
  - the body is not callable on its own
  - the builtin is variadic over the body's inputs, so checking `x` against
    `_interior` needs the builtin typed from the body's signature

#### What each variant needs

F = frontend syntax, T = type system, L = lowering.

| Option                 | Needs                                                                                                                                                                         |
| ---------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 nested `def`         | F: nested `def` in `field_operator`, closure capture. T: captured variables typed from the enclosing scope. L: hoisting of the nested scan.                                   |
| 2 call-site `init=`    | F: `init=` keyword at the call, decorator init optional. T: checked against the carry annotation. L: nothing, `init` is already a scan argument.                              |
| 3 string               | F: string -> implicit keyword parameter; expression parser if expressions are allowed. T: type from the carry annotation, no static checking. L: nothing.                           |
| 4 decorator + `scan`   | F: body decorator (name open); `scan` builtin taking the body, its inputs, `init`, `axis`, `forward`, `range`. T: builtin typed from the body's signature (inputs, carry). L: nothing. |

Decision (25 Nov): Option 4, JAX-scan style. Open: the name of the body
decorator. Candidates:

- `scalar_operator`: says what the body is, a per-level function on scalars
  and `KView`s, in line with `field_operator` and `scan_operator`. Such a
  function is also callable from a field operator on K-less values, which
  removes the `*_scalar` field-operator twins workaround.
- `scan_pass`, `scan_body`: say what the body is for; not reusable outside a
  scan.

Recommendation: `scalar_operator`. For the builtin, one `scan` suffices: the
inclusive or exclusive variant follows the carry annotation (`KView` carry:
exclusive). Separate names `scan_exclusive`/`scan_inclusive` (as in Boundary
Conditions, Option 1) only if the variant should be visible at the call.

### Boundary conditions

```python
def two_sided(x: Column, bottom: float, top: float) -> Column:
    out = np.empty_like(x)
    out[0] = bottom  # bottom BC
    for k in range(1, x.size - 1):
        out[k] = 0.5 * out[k - 1] + x[k]
    out[-1] = top  # top BC
    return out
```

#### Option 1: Using init:

```python
@scan_pass
def _interior(out: KView[float], x: KView[float]) -> float:
    return 0.5 * out[-1] + x[0]

@field_operator
def two_sided(x: IKField, bottom: float, top: float) -> IKField:
    interior = scan_exclusive(_interior, x, init=bottom, range=x.domain[K][:-1]) # K[0] written from init, body on K[1:-1]
    return concat_where(x.domain[K][:-1], interior, top)  # top BC outside the scan
```

- Advantages:
  - no `index_var="level"`
  - better compatibility with JAX
  - the exclusive init means accesses to past levels (`out[-1]` on the first
    level) need no protection, e.g. by the init value itself
- Disadvantages:
  - covers only one-sided boundary conditions that are the same on all
    levels, anything else needs `concat_where`
  - needs a solution to pass runtime values to the scan (see above)

#### Option 2: Using if-condition:

```python
@scan_operator(index_var="level", init=0.0)  # init never read
def two_sided(out: KView[float], level: K, x: KView[float], bottom: float, top: float, grid_info: GridInfo) -> float:
    if level == K(0):
        return bottom
    elif level == K(grid_info.nz - 1):
        return top
    else:
        return 0.5 * out[-1] + x[0]

    
@scan_operator(index_var="level", init=0.0)  # init never read
def two_sided(out: KView[float], level: K, x: KView[float], bottom: float, top: float, grid_info: GridInfo) -> float:
    if level == K(0):
        return bottom
    elif K(0) < level < K(grid_info.nz - 1):
        return 0.5 * out[-1] + x[0]
    else:
      return top

two_sided(x, bottom, top, grid_info)
```

- Advantages:
  - more flexible and easier to understand
- Disadvantages:
  - harder to check correctness
  - the init value is not used
  - needs a way to access the index inside the operator (see below)

Note, from the frontend perspective: if we don't want the user to need to
take care of keeping book of the iteration he is in, then the init value has
meaning when the scan is inclusive (meaning output of the scan pass is the
output of the scan operator on the first level(s)).

#### What each variant needs

F = frontend syntax, T = type system, D = domain/extent analysis, L = lowering.

| Option           | Needs                                                                                                                                                                                                                                                                                                                                                                  |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 `init`         | The exclusive scan (F, T, D, L as in "Inclusive vs. exclusive") plus a runtime init (one of the four options above). D: `range=` for the body's sub-range. Two-sided: `concat_where` + `interior(Koff[-1])` outside (composition.1), or `end=` (A1.4).                                                                                                                      |
| 2 `if`-condition | F: index access (one of the two options below); `if` on index conditions; `init` optional. T: index type `K`, end anchor. D: guard-refined extents (`out[-1]` under `level != K(0)`). L: the k-loop must be split into one branch-free loop per region of the index conditions (level 0, interior, last level), as GridTools intervals do; this must be guaranteed, not an optional optimization, else every interior level evaluates the boundary branches (A2 today). |

Decision (25 Nov): Option 1 preferred.

### Accessing index inside the operator

(currently used only in B2 and if-condition variant for BCs)

```python
def argmin(x: Column) -> int:
    best, k_best = np.inf, 0
    for k in range(x.size):
        if x[k] < best:
            best, k_best = x[k], k
    return k_best
```

#### Option 1: Index_var parameter:

```python
@scan_operator(fold=True, index_var="level", init=(np.inf, K(0)))
def argmin(state: tuple[float, K], level: K, x: KView[float]) -> tuple[float, K]:
    best, k_best = state
    if x[0] < best:
        return x[0], level
    return best, k_best
```

- Advantages:
  - the level is a typed parameter, visible in the signature
  - no new builtin
- Disadvantages:
  - the parameter is not passed at the call, so signature and call differ
  - a string in the decorator names the parameter, with no static link
  - only available in scan bodies

#### Option 2: Introduce Index builtin:

```python
@scan_operator(fold=True, init=(np.inf, K(0)))
def argmin(state: tuple[float, K], x: KView[float]) -> tuple[float, K]:
    best, k_best = state
    level = index(K)  # GTIR already has `index(dim)` (used by the concat_where transformation)
    if x[0] < best:
        return x[0], level
    return best, k_best
```

- Advantages:
  - signature and call match
  - also usable in field operator bodies
  - GTIR already has `index(dim)`
- Disadvantages:
  - a new frontend builtin
  - the level is not visible in the signature
  - the builtin yields a field over `K` that has to be read at the current
    level inside the scan

`index_var` and the `index` builtin only differ in how the body obtains the
current level. Both need the same index type `K` for what the body does with it:

- literals: `K(0)` (BCs, B2)
- comparison with the running index: `level == K(0)`, `level < K(2)` (A1.1)
- `±const` arithmetic: `K(grid_info.nz - 2) <= level` (C1)
- end anchor for the last level: a runtime scalar `K(grid_info.nz - 1)` or an anchor resolved against the scan range (`K.stop - 1`)
- conversion from an `int32` field: `level == k_start` with `k_start` per column (C3)
- usable as carry and output element type: `(best, k_best)` in B2

#### What each variant needs

F = frontend syntax, T = type system, L = lowering.

| Option        | Needs                                                                                                                                                                      |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 `index_var` | F: decorator keyword, parameter removed from the call signature. T: index type `K` (list above). L: as Option 2, the parameter is bound to GTIR `index(K)`. |
| 2 `index`     | F: `index(dim)` in scan (and field operator) bodies. T: index type `K` (list above). L: GTIR `index(dim)` (an integer field over `dim`), read at the current level inside the scan. |

#### `reduce` and `fold` (B1–B4) and the index

B1–B4 return one value per column and nothing per level. Two ways to write
them:

- `gtx.sum`, `gtx.max` over `K` for fixed-op reductions (B1): no scan.
- `fold=True` on a scan body for the rest: B2 (argmin, the index in the
  carry), B3 (first hit, the index is the result; `exit_condition` for early
  exit), B4 (masked depth, a count in the carry). The carry is plain
  (inclusive, init = identity) and its final value is returned K-less. This is
  `functools.reduce`, or `jax.lax.scan` with the per-level output dropped. In
  the Option 4 style it is a second builtin, `fold(body, x, init=...)`.

Relation to the index: in B2–B4 the index is a *value* stored in the carry
and returned, not only a condition. Both index options provide a `K`-typed
value, so both work for folds. The builtin is preferred because:

- a fold has no per-level output, so the index is just another K-bearing
  input of the body; a decorator keyword that takes over a parameter adds
  nothing;
- `index(K)` is also needed in field operators (`concat_where` regions,
  `K`-valued fields from `int32` as in C3), so one builtin covers all uses.

Decision (25 Nov): Option 2, the `index` builtin. `fold` stays independent of
the index access.

### Define scan output domain

`range=` at the call, else the full K range of the K-bearing inputs (never
inferred backward from the consumer).

```python
scan(w, range=named_range(K, k_start, k_end))  # k_start, k_end: absolute integer levels
```

`range=` is a 1D domain over `K`. First step: constructed only from absolute
indices, `named_range(K, start, stop)` with scalar `int32` arguments (a
runtime scalar, so `grid_info.nz - 1` works). Later: the relative forms used
in the examples above, `x.domain[K][:-1]` and `extend(x.domain[K], 1)`, which
need domain slicing in the frontend. Per-column bounds (a field `k_start`,
C3) are not a domain but a mask: rejected, or lowered to a guard.

### kview in the inputs


```python
def body(out: KView[float], x: KView[float], c: float, mask: KView[bool]) -> float:
    x[0]       # current level
    x[-1]      # previous level
    x[1]       # lookahead
    x[0:m]     # window over a local dimension
    x[-1/2]    # staggered neighbour (A1.2)
    c          # K-less input
```

#### What it needs

F = frontend syntax, T = type system, D = domain/extent analysis, L = lowering.

| Variant        | Needs                                                                                                                                                                                                                                                                       |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `KView` inputs | F: `KView[T]` annotation, literal-offset subscripts (`x[-1]`, `x[1]`), slices (`x[0:m]`). T: `KView[T]`, static-offset `__getitem__`, `x: T` sugar, K-less inputs as plain values, window slices over a local dimension. D: per-input extents, guard-refined, checked against the range (no implicit shrinking). L: k-caches (GTFN), pre-shifted leaves (JAX), shifted views (embedded); half offsets blocked on staggering. |

### kview in the carry

```python
def body(carry: KView[float, m], ...) -> float  # carry[-1..-m] forward, carry[1..m] backward; carry[0] unreadable
```

- `KView[T, m]`: `m` is the number of previously written levels the body may
  read (`carry[-1]` is the value returned one level ago, the return value is the
  implicit `carry[0]`) and the number of levels the init supplies. A missing
  count means `m = 1`; it is written when more is needed (`KView[float, 2]`
  in A1.1).
- the `m` init levels are *written*: they are the first `m` levels of the
  range, the body runs on the rest (composition.2/4, A1.1). Forms: scalar or
  K-less field (broadcast), tuple of `m`, field slice of `m` levels.
- plain carry (`state: float`, C2): init is the carry before the first level,
  not written (today's semantics).
- tuple carry mixes both (A2); non-output slots never materialized.
- `fold=True`: nothing written, final carry returned K-less (B2, B3).

Three ways to declare the history depth `m`, shown for A1.1 (reads two
levels back):

#### Option 1: Type parameter `KView[T, m]`:

```python
@scan_operator(init=(x[K(0):K(2)], y[K(0):K(2)]))
def recurrence(state: tuple[KView[float, 2], KView[float, 2]], x: KView[float], y: KView[float]):
    u, v = state
    return x - 0.5 * u[-1] * v[-1], y + u[-2] * v[-1]
```

- Advantages:
  - the count sits next to the `u[-2]` reads it permits
  - the init is checked against it (`m` levels)
  - different depth per tuple slot is expressible
- Disadvantages:
  - a type with a value parameter
  - the carry annotation differs from the input annotation

#### Option 2: Decorator argument `history=m` (havogt §4.6):

```python
@scan_operator(history=2, init=(x[K(0):K(2)], y[K(0):K(2)]))
def recurrence(state: tuple[KView[float], KView[float]], x: KView[float], y: KView[float]):
    u, v = state
    return x - 0.5 * u[-1] * v[-1], y + u[-2] * v[-1]
```

- Advantages:
  - the count sits next to `axis` and `forward`
  - carry and input annotations look the same
- Disadvantages:
  - one depth for the whole carry
  - the reads the body may do are not visible in the signature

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

Examples where a value must be carried that is not a previous output level,
i.e. not covered by the `KView` carry:

```python
# A2 latch: the flag is state, never an output ([icon4py/muphys/2])
@scan_operator(init=(0.0, False))
def activated(state: tuple[float, bool], x: float, mask: bool) -> tuple[float, bool]:
    out_km1, active = state
    active = active or mask
    return (out_km1 + x if active else out_km1), active


# a per-level value needed at the next level, too expensive to recompute and not an output
# (ICON graupel: the fall speed `zvzr` computed at level k for level k+1, gscp_graupel.f90:1406)
@scan_operator(init=(0.0, 0.0))
def with_cached(state: tuple[float, float], x: float) -> tuple[float, float]:
    out_km1, v_km1 = state
    v = expensive(x)  # placeholder for the costly per-level expression
    return out_km1 + v_km1 * x, v
```

Further cases: the muphys `_precip_and_t` carry, fluxes and fall speeds per
species next to the outputs [icon4py/muphys/1]; B2–B4 folds, where the whole
carry is non-output (`(best, k_best)`). The level counter is covered by the
index builtin. See also the Fortran forms in
[[personal/tehrengruber/scan-design/scan-discussion|scan discussion]], TODO 2.

#### What each variant needs

F = frontend syntax, T = type system, D = domain/extent analysis, L = lowering.

| Option               | Needs                                                                                                                                                                                                                                 |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 `KView[T, m]`      | F: `KView[T, m]` annotation with an integer parameter, `out[-k]` subscripts. T: `KView[T, m]`, `m` static, direction-dependent offsets, `m`-level init forms. D: init written as the first `m` levels. L: `m`-tuple desugar, flush k-caches, non-output slots not materialized. |
| 2 `history=m`        | F: decorator keyword. T, D, L: as Option 1, with one `m` for the whole carry.                                                                                                                                                          |
| 3 tuple carry        | nothing (today).                                                                                                                                                                                                                      |

`fold=True` (nothing written, K-less result) and `exit_condition` (early exit,
B3) are independent of the history declaration and apply to plain carries too
(B2, B3).

### Should we split out and carry?

#### Option 1: Today's tuple carry, every slot emitted

```python
@scan_operator(init=(0.0, 0.0))
def _fall(state: tuple[float, float], q: float, sink: float, dt: float) -> tuple[float, float]:
    _, qn_above = state
    qn = (q + sink * qn_above) / (1.0 + sink)
    return (qn - q) / dt, qn

tend, _ = _fall(q, sink, dt)  # the wrapper discards the carry-only slot
```

- Advantages:
  - nothing new
- Disadvantages:
  - non-output slots are materialized or sliced away (`discarded carry`,
    `pass-through carry`, `last-level slice`); the discard is wrapper
    boilerplate (`_icon_graupel_scan` unpacks a 28-tuple to keep 11)
  - "not materialized" can only be inferred from the wrapper discarding
    slots, which requires the scan and its consumer to be visible together
    (within one field operator today)

#### Option 2: By type (current draft)

`KView[T, m]` slots are outputs, their history is the carry; plain-typed
slots are carry only. A2: `state: tuple[KView[float], bool]`.

- Advantages:
  - no extra syntax, the annotation already distinguishes the two
  - per slot the right init: exclusive for output slots, inclusive for carry
    slots
- Disadvantages:
  - a slot that is written but never read back still needs a `KView`
    annotation
  - the output type of the scan is derived from the carry type, not visible
    in the signature

#### Option 3: JAX style, `(carry, out)` return

Exactly `jax.lax.scan` (checked in the jax sources,
`jax/_src/lax/control_flow/loops.py`): the pass is `f: (c, a) -> (c, b)` and
*always* returns both — a plain tuple, no extra return data structure. The
first element is the new carry, the second the per-level output; `b` may be
any pytree, including the empty one (`None`) when nothing is emitted per
level, and carry == out is `return c, c`. The call returns the pair
`(final carry, stacked outputs)`, so the final carry comes back without the
`last-level slice` workaround.

```python
@scan_operator(init=0.0)
def fall(qn_above: float, q: float, sink: float, dt: float) -> tuple[float, float]:
    qn = (q + sink * qn_above) / (1.0 + sink)
    return qn, (qn - q) / dt  # (carry, out)

qn_final, tend = fall(q, sink, dt)  # final carry, stacked per-level outputs
```

- Advantages:
  - output and carry are explicit in the signature; the pair return type
    names both
  - identical to `jax.lax.scan`, the compatibility target, so ports are
    mechanical
  - the init is one part, the carry seed; the final carry is returned, which
    covers the B reductions (`out = None`) without a separate mechanism
- Disadvantages:
  - an output that is read back (every A1 recurrence) is returned twice, or
    the carry holds a `KView` of it again: two mechanisms for one thing
  - every scan pays the pair syntax, including the common case carry == out
    (today's bodies would all become `return x, x`)

#### Option 4: `project=` — a lambda filters the carry

The body keeps today's shape (one tuple, fully carried); a projection given on
the decorator picks what leaves the scan, per level:

```python
@scan_operator(init=(0.0, 0.0), project=lambda tend, qn: tend)
def fall(state: tuple[float, float], q: float, sink: float, dt: float) -> tuple[float, float]:
    _, qn_above = state
    qn = (q + sink * qn_above) / (1.0 + sink)
    return (qn - q) / dt, qn

tend = fall(q, sink, dt)  # only project(*carry) comes back
```

- Advantages:
  - the common case is untouched: no `project` means identity, today's
    semantics
  - the discard moves from every call site into the one definition, and the
    lambda's parameter names label the slots of an otherwise positional carry
- Disadvantages:
  - the projection must stay a pure slot selection for "non-output slots not
    materialized" to be checkable (a general lambda smuggles in a
    post-processing stage)
  - the call result's type comes from the lambda, not from the body's return
    annotation

#### What each variant needs

F = frontend syntax, T = type system, L = lowering.

| Option           | Needs                                                                                                                                                         |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 tuple carry    | nothing (today).                                                                                                                                              |
| 2 by type        | T: output type = the `KView` slots of the carry; per-slot init form. L: non-output slots kept in registers or k-caches, never materialized; output slots flushed. |
| 3 `(carry, out)` | F: pair return, a plain tuple. T: return type is the pair `(c, b)`; the call's type is `(c, stacked b)`. L: as Option 2.                                     |
| 4 `project=`     | F: decorator keyword taking a slot-selection lambda. T: output type = the projected slots. L: as Option 2.                                                   |

Decision: Let's take the jax scan. It is compatible and easy. Might add a little boilerplate (we should investigate this), but this could be solved when needed.

### Reductions

Open questions:
- Do we need to be able to specify the range in the dimension we reduce over? If so we need to decide on a syntax? Slicing like in numpy or passing a range argument?
- Reducing over everything would need forward domain analysis. In a first step we can just use explicit ranges. Let's look at what patterns we actually have.

Decision:
We take the jax reduce. sum etc. we can decide based on the availability of generics. Reinvestigate neighbor sum, it should have the same syntax.

[icon4py/muphys/1]: https://github.com/C2SM/icon4py/blob/515763c3e42776c35a7751ce7173c412392dbec4/model/atmosphere/subgrid_scale_physics/muphys/src/icon4py/model/atmosphere/subgrid_scale_physics/muphys/implementations/graupel.py#L175
[icon4py/muphys/2]: https://github.com/C2SM/icon4py/blob/515763c3e42776c35a7751ce7173c412392dbec4/model/atmosphere/subgrid_scale_physics/muphys/src/icon4py/model/atmosphere/subgrid_scale_physics/muphys/implementations/graupel.py#L64
