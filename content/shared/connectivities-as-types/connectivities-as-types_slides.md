---
title: "Connectivities as types — slides"
author: egparedes
tags: [type-system, connectivities, local-dimensions, offset-provider, dimensions, staggering, slides]
created: 2026-10-01
status: final
paginate: true
---

## Rendering this deck

```console
npx -y @marp-team/marp-cli@4 --no-stdin \
    connectivities-as-types_slides.md --html -o /tmp/deck.html
```

- **`--no-stdin` is required** — without it marp-cli waits on stdin and looks like a hang
- add `--pdf` for a PDF; that path needs a Chromium-family browser
- the first run downloads marp-cli and may take several minutes, later runs under a second
- the file also reads as an ordinary page in the garden, scrolling rule to rule

→ [Appendices](connectivities-as-types#appendices)

---

# Connectivities as types

One declaration for offset, local dimension and provider key

ADR 0030 (dimensions) · ADR 0031 (connectivities)

> **Appendix** to [Connectivities as types](connectivities-as-types), summarising the note it is published alongside; where the two disagree the note is authoritative. Every slide links the section it compresses, and the deck adds no facts of its own. Rendering instructions are on the slide before this one.

---

## Today: four strings must agree

```python
V2EDim = Dimension("V2E", kind=DimensionKind.LOCAL)                # (N3) local dim name
V2E    = FieldOffset("V2E", source=Edge, target=(Vertex, V2EDim))  # (N1) tag, (N2) variable
program(..., offset_provider={"V2E": table})                       # (N4) provider key
```

Four independently authored strings, none checked against the others at declaration time. One of them is hidden: N2, the Python *variable* name the `FieldOffset` happens to be bound to.

→ [Four strings, one dict lookup](connectivities-as-types#four-strings-one-dict-lookup)

---

## Which string wins depends on the path

| Path | Operation | String used |
| --- | --- | --- |
| embedded | shift `a(V2E[1])` | N1 `FieldOffset.value` |
| embedded | `neighbor_sum(axis=V2EDim)` | N3 `axis.value` |
| compiled | shift | **N2 `foast.Name.id`** |
| compiled | reduction | **N2 `foast.Name.id`**, then N3 `ListType.offset_type.value` |
| compiled | sparse field argument | N3 `dim.value` |

Confirmed by execution: embedded and compiled key the *same* program on *different* strings.

→ [Four strings, one dict lookup](connectivities-as-types#four-strings-one-dict-lookup)

---

## Proposed: the connectivity is a class

```python
class V2E(NeighborConnectivity[V, E], max_neighbors=6, min_neighbors=5):
    class Local(LocalIndex): ...

neighbor_sum(a(V2E), axis=V2E.Local)
program(a, out=out, offset_provider={V2E: v2e_table})
```

The class *contains* its local dimension and *is* its own provider key. Nothing is ever an instance of `V2E`; it holds no data.

→ [Concepts](connectivities-as-types#concepts) · [Sketch](connectivities-as-types#sketch)

---

## Identity is the qualified Python name

`tag = f"{cls.__module__}:{cls.__qualname__}"`

- dimension classes with equal `DimensionDefinition`s are the same dimension: a re-run cell is no new dimension
- below the frontend a dimension is a **`DimensionDefinition` value**: nothing is imported from a tag
- a dimension pickles as its definition, so notebook dimensions reach compile workers; `<locals>` dimensions are rejected
- a connectivity compares by its `ConnectivityRef`: re-run unchanged it is the same connectivity, with other dimensions or counts a different one
- the IR names a connectivity by its `offset_tag` = the tag of its nested `Local` (a sharer: its own tag), so shifts, reductions and sparse arguments find one table under **one** string

→ [Identity](connectivities-as-types#identity-is-the-qualified-python-name)

---

## What a Python type can and cannot say

The "true" type of a local index is `Fin<degree(table, v)>` — it depends on the table *value*. Python types cannot mention values.

- **in the type**: *which* neighbor relation (`V2E.Local`), domain, codomain, declared counts
- **at bind time**: `check_neighbor_table` — dtype, skip value, actual width
- **given up**: per-element valence

That split is what lets DSL code be written, checked and compiled before any mesh is loaded, and one compiled program serve many meshes.

→ [Binding model](connectivities-as-types#binding-model)

---

## Dimensions: three new classes under one root

```
Index                                     # the root; every annotation says this
├── AnyCartesianIndex                     # a cell class of a Cartesian axis
│   ├── CartesianIndex                    # ← declared; what users subclass
│   └── Staggered[D: CartesianIndex]      # derived
├── LocalIndex                            # a neighbor index; not an axis
└── (direct subclasses)                   # mesh locations V/E/C
```

Below the root, so nothing widens and `LocalIndex` does not move.

→ [Cartesian axis dimensions](connectivities-as-types#cartesian-axis-dimensions)

---

## Four checks become static

| Rejected | Today | With the axis levels |
| --- | --- | --- |
| `Staggered[Staggered[K]]` | runtime `TypeError` | static |
| `Staggered[V2E.Local]` | runtime `TypeError` | static |
| `Staggered[C]` | nothing rejects it | static |
| `C + 1`, `V2E.Local + 1` | runtime `kind` check | static |

No half-cells on an unstructured mesh. Verified with mypy and pyright in `staggered_probe.py`.

→ [Cartesian axis dimensions](connectivities-as-types#cartesian-axis-dimensions)

---

## Why two levels, not one

An axis of a Cartesian grid is a 1-dimensional CW complex: exactly **two** cell classes. A declared axis and its `Staggered[·]` name those two; `Staggered` swaps them.

So a staggered dimension *is itself* an axis — the asymmetry is **declarational**, not semantic. That is the level the bound must name, and it is why there is nothing to nest.

In *n* dimensions the grid is the product complex, so `Dims[...]` is one staggering bit per axis — finer than a form degree.

→ [Staggering appendix](connectivities-as-types_staggering)

---

## What it deletes

`FieldOffset` · bare-name provider keys · the `_Staggered` name prefix · `_CONST_DIM` as a magic name · `SparseTag` · `NamedIndex` · the dimension half of the mypy plugin · the `V2EDim`-next-to-`V2E` convention

Of ten cross-object identity constraints: **six dissolve**, three collapse into one bind-time check, one remains.

→ [What it deletes](connectivities-as-types#what-it-deletes) · [Effect per layer](connectivities-as-types#effect-per-layer)

---

## Where it stands

| PR | Contents |
| --- | --- |
| #3091, #3087, #3088, #3092 | preparations (merged), `NamedRange` → `DimensionRange` |
| #3097 | `NamedIndex` → `Index`, `DimensionRange` → `IndexRange` (open) |
| A #2899 | dimensions as classes, `DimensionDefinition`, `Staggered[D]`, ADR 0030 |
| B #2907 | `NeighborConnectivity`, `ConnectivityRef`, `LocalIndex` (kind `LOCAL` stays), shared local dimensions, ADR 0031 |
| C #2910 | providers keyed by declarations, checked at every entry point; `FieldOffset` removed; migration script |
| D #2912 | `MultiIndex` (shape checked, not the owner), embedded positions keyed by `DimensionDefinition` |

ICON4Py: the script rewrites 10 files and reports 52 string provider keys to rekey.

→ [Implementation](connectivities-as-types#implementation)

---

## Open, and worth arguing about

- **naming** — convergence with the chain proposals is still open
- **the mesh proposal** — does a `Mesh` bind the typed declarations?
- **`kind`** — four jobs in one enum; it should shrink, not grow
- **the index origin of a bound table** — UGRID standardizes `start_index`; validating against a codomain range needs a target range the API has not got
- **alignment** — `Staggered[D](i)` at `i − ½` is hard-coded; both conventions exist in production

→ [Open questions](connectivities-as-types#open-questions--follow-ups)
