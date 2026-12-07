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

@scan_operator(index_var="level", init=(0.0, 0.0))
def recurrence(state: tuple[KView[float], KView[float]], level: K, x: KView[float], y: KView[float]):
  u, v = state
  if level < K(2):
    return x, y
  else:
    return (x-0.5*u[-1]*v[-1], y + u[-2] * v[-1])

@scan_operator(init=(x[K(0):K(2)], y[K(0):K(2)]))
def recurrence(state: tuple[KView[float, 2], KView[float, 2]], x: KView[float], y: KView[float]):
  u, v = state
  return (x-0.5*u[-1]*v[-1], y + u[-2] * v[-1])
```

#### [[personal/tehrengruber/scan-design/scan-patterns#a1|A1.2]]

```python
# example A1.2 — pseudo-numpy: half indices mark the interface (staggered) grid
p[-1/2] = 0.0
for k in range(n):
    p[k + 1/2] = p[k - 1/2] + rho[k] * g * dz[k]
    
@scan_operator(init=0.0)
def example_a1_2(p: KView[float, 1], rho: KView[float], g: float, dz: KView[float]):
	return p[-1] + rho[-1/2] * g * dz[-1/2]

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
    
@scan_operator(index_var="level", init=0.0)
def inclusive(out: KView[float], level: K, seed: float, w: KView[float]):
    if level==K(0):
      return seed
    else:
      return out[-1] + w[-1]
      
inclusive(seed, w, range=extend(w.domain[K], 1))

@field_operator
def inclusive(seed: float, w: Field)-> Field
	@scan_operator(init=seed)
	def inclusive_pass(out: KView[float], w: KView[float]):
	    return out[-1] + w[-1]
	return inclusive_pass(w, range=extend(w.domain[K], 1))
      
inclusive(seed, w)
# 1 in KView[float, 1] describes number of previous levels that can be accessed (the first level gets init value)
```

#### [[personal/tehrengruber/scan-design/scan-patterns#a1|A1.4]]

```python
# example A1.4
def neighbour_inputs(y: Column) -> Column:
    out = np.zeros_like(y)
    for k in range(1, y.size - 1):  # the lookahead shrinks the output range by one level
        out[k] = 0.5 * out[k-1] + y[k + 1]
    return out

@field_operator
def neighbour_inputs(...)
	@scan_operator(index_var="level")
	def scan(out: KView[float], level: K, x: KView[float], y: KView[float]):
	    if level==K(0) or level==K(mesh.num_levels-1):
	      return 0
		else:
		  return 0.5 * out[-1] + x[-1] - y[1]
    
    return scan(x, y, range=domain) # TODO: complete domain
    
@field_operator
def neighbour_inputs(...)
	@scan_operator(init=0.0, end=0.0)
	def scan(out: KView[float], x: KView[float], y: KView[float]):
		return 0.5 * out[-1] + x[-1] - y[1]
    
    return scan(x, y, range=domain) # TODO: complete domain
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

@scan_operator(index_var="level", init=(False, 0.0))
def activated(state, level: K, q: KView[float], mask: KView[float]):
	active, out = state
	active |= mask[0]
	if level == K(0):
	    return active, 0.5 * q[0] if active else q[0]
	else:
		return active, 0.5 * (out[-1] + q[0]) if active else q[0]

@scan_operator(init=(mask[0], where(mask[0], 0.5 * q[0] , q[0])))
def activated(state, q: KView[float], mask: KView[float]):
	active, out = state
	active |= mask[0]
	return active, 0.5 * (out[-1] + q[0]) if active else q[0]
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
@scan_operator(init=(0.0, 0.0))
def _fall(state: tuple[float, float], q: KView[float], sink: KView[float], dt: float):
    _, qn_above = state
    qn = (q[0] + sink[0] * qn_above) / (1.0 + sink[0])
    return (qn - q[0]) / dt, qn

@field_operator
def fall(q: IKField, sink: IKField, dt: float) -> IKField:
    tend, _ = _fall(q, sink, dt)  # discarded carry
    return tend
```

Production occurrences and the open design question: "should we split out and
carry?" under Requirements.

#### [[personal/tehrengruber/scan-design/scan-patterns#b1|B1]]

```python
# example B1
def column_sum(x: Column) -> np.float64:
    return np.sum(x)  # K removed: one value per column
    
gtx.sum(x, axis=K)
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
    
@scan_operator(fold=True, index_var="level", init=(x[0], K(0)))
def argmin_gather_selection(state, level: K, x: KView[float], y: KView[float]):
	best, k_best = state
	if x[0] < best:
		return x[0], level
	else:
		return best, k_best
			
@field_operator
def argmin_gather(x: Field, y: Field) -> float, Field:
	best, k_best = argmin_gather_selection(x, y)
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

@scan_operator(exit_condition=True, init=None)
def scan(_: tuple[bool, float], h: KView[float], p: KView[float], fill: float):
	if p[0]:
		return True, h
	return False, fill
```

#### [[personal/tehrengruber/scan-design/scan-patterns#b4|B4]]

```python
# example B4
def masked_sum(w: Column, depth: int) -> np.float64:  # depth: per-column, runtime
    s = np.float64(0.0)
    for k in range(depth):  # data-dependent trip count
        s = s + w[k]
    return s

gtx.sum(w[depth:])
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

@scan_operator(index_var="level", init=0.0)
def regions(out: KView[float], level: K, x: KView[float], grid_info: GridInfo):
    if level < K(2):
        return x[0]
    elif K(grid_info.nz - 2) <= level:
        return out[-1] - x[0]
    else:
        return 0.5 * out[-1] + x[0]
        
@field_operator()
def regions(...)
	@scan_operator(init=x[K(0):K(2)])
	def regions(out: KView[float], x: KView[float], grid_info: GridInfo):
		return 0.5 * out[-1] + x[0]
	out = regions(x, grid_info, range=x.domain[:-2])
	out = concat_where(K < (grid_info.nz - 2), out, out[K-1] - x)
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

@field_operator
def seeded(dz_rho_g: Field, p_surface: Field) -> Field:
	@scan_operator(init=p_surface)
	def seeded_pass(p: float, dz_rho_g: float) -> float:
		return p * exp(dz_rho_g)
    return seeded_pass(dz_rho_g)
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

@scan_operator(index_var="level", init=0.0)
def start_at(out: KView[float], k_start: K, level: K, x: KView[float], seed: float):
    if level == k_start:
        return seed
    else:
        return 0.5 * out[-1] + x[0]

# k_start is per-column data: the output domain itself is data-dependent
start_at(k_start, x, seed, range=named_range(K, k_start, x.domain[K].stop))

@field_operator
def seeded(k_start, x, seed: Field) -> Field:
	@scan_operator(init=seed)
	def start_at(out: KView[float], x: KView[float]):
		return 0.5 * out[-1] + x[0]
	return start_at(x, range=named_range(K, k_start, x.domain[K].stop))

# k_start is per-column data: the output domain itself is data-dependent
seeded(k_start, x, seed)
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

@scan_operator(index_var="level", init=0.0)
def windowed_scan(out: KView[float], level: K, x: KView[float], m_max: int):
    window = gtx.sum(x[0:m_max])  # lookahead window over the input
    if level == K(0):
        return window
    else:
        return 0.5 * out[-1] + window

# x is defined on K(0, n + m_max - 1): the input carries the lookahead levels
windowed_scan(x, m_max, range=named_range(K, 0, n))

@scan_operator(init=gtx.sum(x[0:m_max]))
def windowed_scan(out: KView[float], x: KView[float], m_max: int):
    window = gtx.sum(x[0:m_max])  # lookahead window over the input
    return 0.5 * out[-1] + window

# x is defined on K(0, n + m_max - 1): the input carries the lookahead levels
windowed_scan(x, m_max, range=named_range(K, 0, n))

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

# the dense dimension as a tuple of fields, the body a tuple comprehension
@scan_operator(index_var="level", init=(0.0,) * N_COMPONENTS)
def per_component(out: tuple[KView[float], ...], level: K, a: tuple[KView[float], ...], b: tuple[KView[float], ...]):
    if level == K(0):
        return tuple(b_i[0] for b_i in b)
    else:
        return tuple(a_i[0] * o[-1] + b_i[0] for a_i, o, b_i in zip(a, out, b))
        
# the dense dimension as a tuple of fields, the body a tuple comprehension
@scan_operator(init=tuple(b_i[K(0)] for b_i in b))
def per_component(out: tuple[KView[float], ...], a: tuple[KView[float], ...], b: tuple[KView[float], ...]):
	return tuple(a_i[0] * o[-1] + b_i[0] for a_i, o, b_i in zip(a, out, b))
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

@scan_operator(index_var="level", init=0.0)
def forward_sweep(out: KView[float], level: K, x: KView[float], y: KView[float], surface: float, grid_info: GridInfo):
    if level == K(0):
        return surface * x[0]
    elif level == K(grid_info.nz - 1):
        return out[-1] + x[0]  # no y[1] to read: the branch bounds the extent
    else:
        return 0.5 * out[-1] + x[0] * y[1]

@scan_operator(init=surface * x[K(0)])
def _forward_sweep(out: KView[float], x: KView[float], y: KView[float], surface: float):
    return 0.5 * out[-1] + x[0] * y[1]

@field_operator
def forward_sweep(x: Field, y: Field, surface: Field) -> Field:
    interior = _forward_sweep(x, y, surface, range=x.domain[K][:-1])
    # the end anchor as a domain split: the last row reads the interior's final value
    return concat_where(x.domain[K][:-1], interior, interior(Koff[-1]) + x)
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

@scan_operator(index_var="level", forward=False, init=0.0)
def back_substitution(out: KView[float], level: K, e: KView[float], f: KView[float], grid_info: GridInfo):
    if level == K(grid_info.nz - 1):
        return f[0]
    else:
        return e[0] * out[1] + f[0]

@scan_operator(forward=False, init=f[K(-1)])  # the last level, visited first
def back_substitution(out: KView[float], e: KView[float], f: KView[float]):
    return e[0] * out[1] + f[0]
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

@scan_operator(index_var="level", init=0.0)
def species(out: KView[float], level: K, q: KView[float], rho: KView[float]):
    if level == K(0):
        return q[0]
    else:
        return out[-1] * sqrt(rho[0]) + q[0]

@scan_operator(init=q[K(0)])
def species(out: KView[float], q: KView[float], rho: KView[float]):
    return out[-1] * sqrt(rho[0]) + q[0]

# written per species; fusing the calls (and the shared sqrt) is the toolchain's job
a, b = species(q_a, rho), species(q_b, rho)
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

@scan_operator(index_var="level", init=0.0)
def running(out: KView[float], level: K, a: KView[float], x: KView[float]):
    if level == K(0):
        return x[0]
    else:
        return a[0] * out[-1] + x[0]

@scan_operator(init=x[K(0)])
def running(out: KView[float], a: KView[float], x: KView[float]):
    return a[0] * out[-1] + x[0]

@field_operator
def peak(a: Field, x: Field):
    out = running(a, x)
    return out, gtx.max(out, axis=K)  # one pass if the toolchain fuses scan and reduction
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

@scan_operator(init=x[K(0)])  # running, as in composition.5
def running(out: KView[float], a: KView[float], x: KView[float]):
    return a[0] * out[-1] + x[0]

@field_operator
def div_then_scan(flux: Field, a: Field) -> Field:
    g = flux(Ioff[1]) - flux  # horizontal-offset producer
    return running(a, g)  # fuses into the scan's k-loop: columns stay independent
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

Sketch vocabulary as in the examples above: `KView[T]` scanned input,
`KView[T, m]` carry with `m` readable previous levels, `K(n)` level literal,
`range=` output domain. Related: havogt's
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

- `x[K(0)]`, `f[K(-1)]`: one level, a K-less field (`IField`); a negative
  literal counts from the end of the field's K domain.
- `x[K(0):K(2)]`, `x[K(-2):]`: a field whose K domain has a *static* length
  (2 here).

The level count `m` of the carry is deduced in this order:

1. from the carry annotation `KView[T, m]`, if the count is written;
2. else from the init: scalar or K-less field -> 1; tuple -> its length (one
   level per element); K-slice with literal bounds -> its static length. A
   slice with runtime bounds (`x[K(k0):K(k0 + 2)]`, `k0` a scalar argument)
   has no static length and is rejected unless the annotation gives `m`;
3. if both are given they must agree, else a type error.

Needs: F: `K(n)` literals and literal-bound slices in `__getitem__` of
fields. T: a K domain of static length for literal slices (a size on the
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
| Exclusive | F: field-valued `init`, K-literal slicing (`x[K(0)]`, `f[K(-1)]`, `x[K(0):K(2)]`), `m`-level init forms. T: `init` checked against the carry annotation, `m` levels of `T` per `KView[T, m]` slot (plain slots of a tuple carry keep the inclusive init, A2). D: the init occupies the first `m` levels of the range, the body runs on the rest; `range=`/`extend` when the output is longer than the inputs (A1.3). L: write the init levels, start the body at level `m`. |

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

Three shapes of carry-only state found in the surveyed code (full sweep under
"should we split out and carry?" below). First: the carry is a transform of
the output, so a `KView` on the output could reconstruct it only by inverting
that transform — cloudsc's fall cascade carries the updated species mass but
emits the tendency [pmap/microphysics/1]:

```python
@scan_operator(init=0.0)
def fall(qn_above: float, q: float, sink: float, dt: float) -> tuple[float, float]:
    qn = (q + sink * qn_above) / (1.0 + sink)  # updated mass, needed by the level below
    return (qn - q) / dt, qn  # the tendency is the wanted output; qn is only carried
```

Second: a value computed on the current level and reused on the next, where
recomputation is possible (it is a function of the previous level's inputs,
reachable through `KView` inputs) but unwanted — `_icon_graupel_scan` carries
the `exp()`-heavy fall-speed factors of the level
above [icon4py/microphysics/1]:

```python
@scan_operator(init=(0.0, 1.0))
def sediment(state: tuple[float, float], qx: float, rho: float) -> tuple[float, float]:
    flx_above, crho_above = state       # computed one level up, carried
    flx_in = flx_above * crho_above     # precip arriving uses the factors of the level above
    crho = exp(0.5 * log(rho0 / rho))   # this level's density factor (expensive)
    return flx_in + qx * rho * crho, crho  # the flux is the wanted output; crho only carried
```

Third: state that is never an output in any form — a latched flag (A2):

```python
# A2 latch: the flag is state, never an output ([icon4py/muphys/2])
@scan_operator(init=(0.0, False))
def activated(state: tuple[float, bool], x: float, mask: bool) -> tuple[float, bool]:
    out_km1, active = state
    active = active or mask
    return (out_km1 + x if active else out_km1), active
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

Should the language distinguish the levels the scan *emits* (out) from state
it only passes level to level (carry)? Today both are one tuple: every carried
value is returned, and the wrapper discards the slots nobody wants
([`discarded carry`](#discarded-carry)). A sweep over the surveyed code bases
(cartesian stencils included — there, any temporary written and read at
`[0,0,±1]` inside a `FORWARD`/`BACKWARD` computation is carry state that never
leaves the scan) finds ~30 occurrences of such state — cataloged as
[[personal/tehrengruber/scan-design/scan-patterns#a3|A3]], example A3 above —
in three classes:

- **Carried input copies** — the previous level's inputs, kept to use them one
  level later: muphys carries `rho` and `t_in` [icon4py/muphys/1],
  `_icon_graupel_scan` carries `qv..qg` and `rho` [icon4py/microphysics/1].
  Covered by `KView` on the *inputs* (`rho[-1]`); no split needed.
- **Delayed outputs** — previous levels of an emitted field (the delay lines
  above). Covered by `KView` on the carry; no split needed.
- **Carry-only computed state** — covered by neither; these need a slot that
  is carried but not emitted:
  - whole-history accumulators, impossible to recompute from any bounded
    window: the Thomas denominator `bet_k = f(bet_{k-1}, …)` in `sim1_solver`
    [pace/fv3/1]; the damped-momentum prefix sums `dmdir` and `p_ref` in
    `ray_fast`, of which only the column total is used (then broadcast back
    up) [pace/fv3/9]; the condensate-free pressure sum `peg` carried in
    lockstep with the emitted `pem` [pace/fv3/4]; the borrow-cascade deficits
    `lower_fix`/`upper_fix` [pace/fv3/7]; the displaced-height cascade `zt`
    and the `no_fall`/`stop_k` latches [pace/shield/5]; `dist_cldtop` and the
    level counter in `_icon_graupel_scan` [icon4py/microphysics/1].
  - values recomputable only at a price, computed at level k and read at k+1
    (second example above): the `exp()`-heavy density factors `crho1o2` and
    `crhofac_qi`, the snow-interception parameters and the saturation
    pressure `qvsw` in `_icon_graupel_scan` — 13 of its 28 slots never leave
    the scan [icon4py/microphysics/1]; the bulk Richardson number `rib` (and
    `h_ag`) in the PMAP boundary-layer height, where outside only the 2D
    height is wanted [pmap/dycore/8]. Contrast muphys, which carries the raw
    inputs `rho`/`t_in` instead and *recomputes* the previous level's fall
    speed from them each level [icon4py/muphys/1] — the code shape this
    class turns into when the derived value is not carried.
  - a carry that is an invertible transform of the output (first example
    above): cloudsc carries the updated species masses `qin..qvn` and the
    `fallsink_qx` factors and emits the tendencies `(qxn - qx)/dt + …`
    [pmap/microphysics/1].

Related but distinct: emitting the full column when only one level is read
outside — the tmx energy diagnostics materialize four running sums whose
"last level is the column integral" [icon4py/tmx/1]; that is a
`fold=True`/`range=` question, not a carry question.

Yes. Non-output state exists (the examples and survey above) and must not be
materialized as a 3D field (the `discarded carry` workaround). Three ways to
say which slots are output:

#### Option 1: By type (current draft)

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

#### Option 2: JAX style, `(carry, out)` return

The body returns `(carry, out)`: `out` is written, `carry` is passed on, as
in `jax.lax.scan(f, init, xs) -> (carry, ys)`.

```python
@scalar_operator
def activated(active: bool, x: float, mask: bool) -> tuple[bool, float]:
    active = active or mask
    return active, (x if active else 0.0)
```

- Advantages:
  - output and carry are explicit in the signature; the return type is the
    output type
  - identical to `jax.lax.scan`, the compatibility target
- Disadvantages:
  - an output that is read back (every A1 recurrence) is returned twice, or
    the carry holds a `KView` of it again: two mechanisms for one thing
  - the init has two parts, the carry seed and the written levels

#### Option 3: Today's tuple carry, every slot emitted

- Advantages:
  - nothing new
- Disadvantages:
  - non-output slots are materialized or sliced away (`discarded carry`,
    `pass-through carry`, `last-level slice`)
  - "not materialized" can only be inferred from the wrapper discarding
    slots, which requires the scan and its consumer to be visible together
    (within one field operator today)

Recommendation: Option 1. It is Option 2 with the split written in the types
instead of the return tuple, and keeps one mechanism for the output's own
history.

#### What each variant needs

F = frontend syntax, T = type system, L = lowering.

| Option           | Needs                                                                                                                                                         |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 by type        | T: output type = the `KView` slots of the carry; per-slot init form. L: non-output slots kept in registers or k-caches, never materialized; output slots flushed. |
| 2 `(carry, out)` | F: two-part return and two-part init. T: return type split into carry and output. L: as Option 1.                                                            |
| 3 tuple carry    | nothing (today).                                                                                                                                              |


[pmap/dycore/2]: https://github.com/PMAP-Project/PMAP/blob/3041d4686f463d877ba51009b4e449435c693683/src/pmap/helmholtz/preconditioner.py#L53
[pmap/dycore/3]: https://github.com/PMAP-Project/PMAP/blob/3041d4686f463d877ba51009b4e449435c693683/src/pmap/helmholtz/preconditioner.py#L65
[pmap/dycore/5]: https://github.com/PMAP-Project/PMAP/blob/3041d4686f463d877ba51009b4e449435c693683/src/pmap/operators/integral.py#L105
[pmap/dycore/7]: https://github.com/PMAP-Project/PMAP/blob/3041d4686f463d877ba51009b4e449435c693683/src/pmap/operators/cloud_cover.py#L248
[pmap/dycore/10]: https://github.com/PMAP-Project/PMAP/tree/fbdad0b0fa4cc9fccd1cc180ea2460e4935f7d63
[pmap/microphysics/1]: https://github.com/PMAP-Project/PMAP/blob/3041d4686f463d877ba51009b4e449435c693683/src/pmap/physics/cloud_microphysics/cloudsc/cy49r1/_stencils/cloudsc_cy49r1.py#L380
[icon4py/muphys/1]: https://github.com/C2SM/icon4py/blob/515763c3e42776c35a7751ce7173c412392dbec4/model/atmosphere/subgrid_scale_physics/muphys/src/icon4py/model/atmosphere/subgrid_scale_physics/muphys/implementations/graupel.py#L175
[icon4py/muphys/3]: https://github.com/C2SM/icon4py/blob/515763c3e42776c35a7751ce7173c412392dbec4/model/atmosphere/subgrid_scale_physics/muphys/src/icon4py/model/atmosphere/subgrid_scale_physics/muphys/implementations/graupel.py#L79
[icon4py/muphys/4]: https://github.com/C2SM/icon4py/blob/515763c3e42776c35a7751ce7173c412392dbec4/model/atmosphere/subgrid_scale_physics/muphys/src/icon4py/model/atmosphere/subgrid_scale_physics/muphys/implementations/graupel.py#L511
[icon4py/muphys/5]: https://github.com/C2SM/icon4py/blob/515763c3e42776c35a7751ce7173c412392dbec4/model/atmosphere/subgrid_scale_physics/muphys/src/icon4py/model/atmosphere/subgrid_scale_physics/muphys/implementations/graupel.py#L488
[icon4py/dycore/1]: https://github.com/GridTools/gt4py/blob/f3b3ab28ecfc4de6ef914d6e7bed17a5447fd43f/tests/next_tests/integration_tests/multi_feature_tests/ffront_tests/test_icon_like_scan.py#L43
[icon4py/diagnostics/1]: https://github.com/C2SM/icon4py/blob/515763c3e42776c35a7751ce7173c412392dbec4/model/common/src/icon4py/model/common/diagnostic_calculations/stencils/diagnose_pressure.py#L15
[icon4py/microphysics/1]: https://github.com/C2SM/icon4py/blob/f8032fd51b104a4fc6322c31cb5a2ad55316203a/model/atmosphere/subgrid_scale_physics/microphysics/src/icon4py/model/atmosphere/subgrid_scale_physics/microphysics/stencils/graupel_stencils.py#L40
[icon4py/tmx/1]: https://github.com/C2SM/icon4py/blob/f8032fd51b104a4fc6322c31cb5a2ad55316203a/model/atmosphere/subgrid_scale_physics/tmx/src/icon4py/model/atmosphere/subgrid_scale_physics/tmx/stencils/energy_update_stencils.py#L71
[pace/fv3/1]: https://github.com/NOAA-GFDL/pyFV3/blob/9df3c68fc15d5361903fa7a0ea007b63e7d0ed9f/pyfv3/stencils/sim1_solver.py#L11
[pace/fv3/4]: https://github.com/NOAA-GFDL/pyFV3/blob/9df3c68fc15d5361903fa7a0ea007b63e7d0ed9f/pyfv3/stencils/riem_solver_c.py#L12
[pace/fv3/7]: https://github.com/NOAA-GFDL/pyFV3/blob/9df3c68fc15d5361903fa7a0ea007b63e7d0ed9f/pyfv3/stencils/fillz.py#L11
[pace/fv3/9]: https://github.com/NOAA-GFDL/pyFV3/blob/9df3c68fc15d5361903fa7a0ea007b63e7d0ed9f/pyfv3/stencils/ray_fast.py#L36
[pace/shield/5]: https://github.com/NOAA-GFDL/pySHiELD/blob/dc85a881d7f72ccfb71dd88c040ba304bb97207c/pyshield/stencils/gfs_microphysics.py#L694
[pmap/dycore/8]: https://github.com/PMAP-Project/PMAP/blob/3041d4686f463d877ba51009b4e449435c693683/src/pmap/diagnostics/boundary_layer_height.py#L87
