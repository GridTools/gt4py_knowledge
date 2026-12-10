---
title: "Connectivities as types: one declaration for offset, local dimension and provider key"
author: egparedes
tags: [type-system, type-checking, dimensions, local-dimensions, connectivities, offset-provider, unstructured, neighbor-sum, reduction, frontend, foast, gtir, embedded, gtfn, dace, nominal-types, dependent-types, metaclass, serialization, fingerprint, staggering, axis-dimensions, cw-complex, exterior-calculus, domain, dimension-kind, ugrid, sgrid, migration, adr, tech-debt, shared-local-dimensions, implemented]
created: 2026-09-17
updated: 2026-12-07
status: final
---

> **TL;DR** A neighbor connectivity in `gt4py.next` is spread over three
> user-authored objects that must agree by *string equality* — the
> `FieldOffset` tag, the local `Dimension` name and the `offset_provider` key —
> plus a fourth, hidden one: the Python variable the `FieldOffset` is bound to.
> Make the connectivity a **class** that *contains* its local dimension, is its
> own provider key, and whose identity — like every dimension's (ADR 0030) — is
> its qualified Python name. In the IR it is named by its nested local
> dimension's tag, so shifts, reductions and sparse arguments all find the table under one
> string:
>
> ```python
> class V2E(NeighborConnectivity[V, E]):
>     class Local(LocalIndex): ...
>
> neighbor_sum(a(V2E), axis=V2E.Local)
> program(a, out=out, offset_provider={V2E: v2e_table})
> ```
>
> `FieldOffset`, bare-name provider keys (`{"V2E": ...}`) and the
> `V2EDim`-next-to-`V2E` naming convention disappear. Of the ten cross-object
> identity constraints in the current tree, six (A1–A5 and A9, the embedded
> position-dict key) dissolve by construction, three (A6–A8) collapse into a
> single bind-time check, and one (A10, the `AxisLiteral` round-trip) remains,
> re-expressed over `DimensionDefinition` instead of `Dimension.value`.

> **Implementation.** The design below is implemented on the stacked
> GridTools/gt4py PRs listed in [Implementation](#implementation) (top branch
> `connectivities-as-types-8-typed-positions`), with ADR 0030 (dimensions as
> nominal types) and ADR 0031 (connectivities as types). The *Problem* section
> and the constraint catalogue in the appendix
> [[shared/connectivities-as-types/connectivities-as-types_research|Tag and name constraints — full catalogue]]
> describe gt4py `main` (`b3c53fa7e`, v1.2.2), the tree the stack is based on.
> For the type-theoretic background — why the local dimension is owned by the
> connectivity, and what a Python type can and cannot say about a neighbor
> table — see
> [[shared/connectivities-as-types/connectivities-as-types_dependent-typing|Background: dependent typing for mesh connectivities]].

> **Relation to existing proposals.** This is the *single-hop base* that
> [[personal/havogt/dependent-local-dimensions/dependent-local-dimensions|Dependent local dimensions and
> connectivity chains]] §6 calls "the shared core" and §9 stages as U0/U1: one
> typed connectivity declaration, derived local dimension, derived offset tag.
> It takes no position on chains, reduction order or the path-vs-forest
> choice, but it does diverge from that proposal's U0/U1 in two places
> (`min_neighbors` instead of `has_skip_values`; a nested `V2E.Local` instead
> of a generic `Local[C]`) — see [Open questions](#open-questions--follow-ups).
> The remap typing it needs is the `Connectivity[NewD, D0]` rule of
> [[personal/havogt/dimension-generic-fields/dimension-generic-fields|Generic dimensions and statically
> typed staggering]], whose Part II also proposed the `Staggered[D]` shape
> used here. It **supersedes** [Dimensions as
> types](https://github.com/GridTools/gt4py_knowledge/blob/main/content/archive/dimensions-as-types.md): the dimension design below (ADR 0030) replaces that note's
> `(name, kind)` value identity and interning registry with qualified-name identity, and
> is stated here in full. It overlaps with
> [[personal/havogt/mesh-and-first-class-halos/mesh-and-first-class-halos|A mesh concept with
> first-class halos]], which proposes replacing the same `offset_provider`
> dict with a Mesh object; this note re-types the dict and should be read as
> the typed substrate that proposal can bind through. The staggering half
> draws its vocabulary from
> [[personal/egparedes/discretization-independent-fd-syntax|A discretization-independent surface
> syntax for finite-difference computations]] §3.3 (half-index notation) and
> §6.5 (the Arakawa placement map); that note's location types sit above this
> one, and its §3.3 cross-link back to here was added alongside this note, so it
> is a pointer rather than independent corroboration.

## Problem / motivation

Line references in this section are against gt4py `main` at `b3c53fa7e`
(v1.2.2, 2026-09-03), relative to `src/gt4py/next/`.

### Four strings, one dict lookup

To use one connectivity on an unstructured mesh, a user today writes:

```python
V2EDim = Dimension("V2E", kind=DimensionKind.LOCAL)                 # (N3) local dim name
V2E    = FieldOffset("V2E", source=Edge, target=(Vertex, V2EDim))   # (N1) tag, (N2) variable name
...
program(..., offset_provider={"V2E": table})                        # (N4) provider key
```

Four independently authored strings — N1 the tag, N2 the Python variable
name, N3 the local dimension's name, N4 the dict key — all of which must be
identical, none of which is checked against the others at declaration time.
Every consumer does `common.get_offset(offset_provider, <some string>)`
(`common.py:1200-1209`), and *which* string it uses depends on the execution
path and the operation:

| Path | Operation | String used | Where |
| --- | --- | --- | --- |
| embedded | shift `a(V2E[1])` | N1 `FieldOffset.value` | `ffront/fbuiltins.py:494` |
| embedded | `neighbor_sum(..., axis=V2EDim)` | N3 `axis.value` | `embedded/nd_array_field.py:983` — with the comment `# assumes offset and local dimension have same name` |
| compiled | shift | **N2 `foast.Name.id`** | `ffront/foast_to_gtir.py:305` (`im.shift(offset_name.id, ...)`) |
| compiled | reduction | **N2 `foast.Name.id`**, then N3 `ListType.offset_type.value` | `ffront/foast_to_gtir.py:331` (`im.as_fieldop_neighbors(str(offset_name), ...)`); `iterator/transforms/unroll_reduce.py:47` |
| compiled | sparse field *argument* | N3 `dim.value` | `codegens/gtfn/gtfn_module.py:95`; `dace/lowering/gtir_to_sdfg.py:581` |

Two of these were confirmed by execution against v1.2.2: embedded and compiled
execution key the *same* program on *different* strings, and a reduction whose
offset tag differs from its local-dimension name raises
`KeyError: "Offset 'Neigh' not found in offset provider."` in embedded while the
roundtrip backend passes it. GridTools/gt4py#1789 lifted the tag = local-dimension
requirement only for the *shift* path under gtfn. The transcripts, the
regression-test coverage and what was read rather than run are in
[[shared/connectivities-as-types/connectivities-as-types_research|the constraints appendix]] §7.

### The declaration duplicates the type

`FieldOffset(value, source=S, target=(T, L))` carries *exactly* the
information in `NeighborConnectivityType(domain=(T, L), codomain=S)` plus a
name — with inverted vocabulary (`FieldOffset.source` is the connectivity's
**codomain**; `target` is its **domain**) and no cross-check between the two.
Three of the identity constraints in the catalogue exist purely to keep this
duplicate in sync, and none is validated eagerly: a mismatch surfaces as a
`KeyError`, a bare `assert`, or — per the #1789 test docstring — silently
wrong results.

### The Cartesian path already solved this

`field(IDim + 1)` builds a `CartesianConnectivity` (`common.py:1241`) and
lowers to `itir.CartesianOffset(domain: AxisLiteral, codomain: AxisLiteral)`
(`iterator/ir.py:99-101`): the IR node carries the two **dimensions**. There
is no *separate* offset tag and no provider lookup. Dimension *names* still
cross gtfn and DaCe as strings (`AxisLiteral.value`, `TagDefinition`,
`i_<dim>_gtx_<kind>` map variables), so the format constraints F5/F8/F9 apply
to both paths; the identity constraints A1–A5 apply to the unstructured path
only. Unstructured shifts still lower to `itir.OffsetLiteral(value: str)` and
a dict lookup. Every constraint above
lives on the unstructured side only, and the reason is not conceptual — it is
that the neighbor *table* has to be supplied at run time, and a string was
the easiest key.

### Concept count

The appendix inventories the vocabulary: **~25 distinct concepts** across 10
layers (5 type-system representations of "an offset", 4 IR node kinds, 8
runtime connectivity classes, 4 provider aliases, 2 connectivity type classes,
2 declaration classes) for
what is one idea — *a mapping between two index spaces, plus a name for it*.

## Proposal

### Concepts

| Concept | Role | Replaces |
| --- | --- | --- |
| `Index` | a dimension is a subclass, an index along it an instance (ADR 0030); the root — mesh locations, axes and local dimensions are all subclasses, so every `type[Index]` annotation at the Python edge keeps its meaning | `Dimension` instances |
| `DimensionDefinition` | an immutable value naming a dimension class (module, qualname, `kind`, whether it is a Cartesian axis, staggered base); what type specifications, the IR and the backends carry instead of the class (see [Identity](#identity-is-the-qualified-python-name)) | `Dimension` instances below the frontend |
| `ConnectivityRef` | the immutable, interned value of a connectivity declaration (module, qualname, the `DimensionDefinition`s of its domain, codomain and local dimension, and its counts); what type specifications, `NeighborTableType` and the backends carry instead of the class | — (new) |
| `IndexRange` | a range on a dimension, `KDim.at(0, 10)`; a point is an index, `KDim(3)`. `field[KDim(5):KDim(10)]` is slice syntax for a range | `DimensionRange`, and `NamedIndex` for a point (#3097 renamed them `IndexRange` and `Index`, and #2899 then makes `Index` the root dimension class) |
| `CartesianIndex(AnyCartesianIndex)` | a **declared Cartesian axis**: an index space with integer index arithmetic and exactly one staggered partner (see [Cartesian axis dimensions](#cartesian-axis-dimensions)). `AnyCartesianIndex` is either cell class of such an axis, declared or derived | — (new; today `kind != LOCAL` is the nearest approximation, and it does not separate a Cartesian axis from a mesh location) |
| `Staggered[D: CartesianIndex]` | the axis's derived partner, at the half-integer positions of `D`; a real class, built once when `D` is declared (see [`Staggered[D]`](#staggeredd)) | the `_Staggered` name prefix |
| `LocalIndex(Index)` | a shorthand for a dimension of kind `LOCAL`, nested in its connectivity or declared on its own; a plain dimension, with no owner, sharers, counts or size (see [The local dimension](#the-local-dimension)) | `Dimension(..., kind=LOCAL)` |
| `NeighborConnectivity[Domain, Codomain]` | the **static part of a neighbor table's type**: the shift handle in DSL code and the provider key; contains its `Local` and carries the optional counts; compares by its `ConnectivityRef`; holds no data and is never instantiated | `FieldOffset`, the `V2EDim` convention |
| `MultiIndex[D, *Ls]` | a position in the product of a primary and local dimensions, a tuple of indices; user-facing, nothing in the toolchain requires it | — (new; the iterator-embedded position dicts are keyed by `DimensionDefinition`s, not name strings) |

A declaration is not a concept beside the neighbor table: it is the half of
the table's type that a Python type can express. The "true" type of a local
index is `Fin<degree(table, v)>` — it depends on the table *value* and on the
element whose neighbors are visited — and Python types cannot mention values.
The declaration keeps what a checker, the IR and the fingerprint can see
(*which* neighbor relation an index belongs to, as the nominal type
`V2E.Local`, plus the domain, codomain and any declared counts); the bound
table completes it at each binding ([Binding model](#binding-model)), and the
value-dependent part becomes a validate-at-the-boundary check whose result is
reused downstream. The
[[shared/connectivities-as-types/connectivities-as-types_dependent-typing|dependent-typing appendix]]
develops this with a worked example and lists what is kept, checked and
given up. The split is what lets DSL code be written, type-checked and
compiled before any mesh is loaded, and one compiled program serve many
meshes.

Nothing is an instance of `V2E`: `NeighborConnectivity` is **not** a
`Connectivity`, and instantiating a declaration raises. The table stays a
`Connectivity` implementation and is *checked against* the declaration.
`Field.premap`/`__call__` accept either a table or a declaration, as they
accepted a `FieldOffset` (which was not a `Connectivity` either).

`LocalIndex` subclasses `Index` rather than a separate
root: `Dimension` is `type[Index]` and eve validates `type[X]` by
`issubclass`, so a sibling root would force every `type[Index]`
annotation in the tree to widen and then admit local dimensions everywhere
anyway. The tree tells local dimensions apart by a runtime `kind` check, and
`NeighborConnectivity[Domain, Codomain]`, whose parameter must be a primary
dimension, checks that it is not local, and `MultiIndex` checks which
of its indices are. `Staggered[D]` instead takes its parameter from a narrower
level *below* the root, which is what lets it reject a local dimension
statically at no widening cost — see [Cartesian axis dimensions](#cartesian-axis-dimensions).

### What stays, and why

The runtime and compile-time connectivity objects of ADR 0019 stay. They are
*produced by* or *checked against* the declaration instead of being authored
in parallel with it, and the two that duplicated the declaration are renamed
and slimmed so that each owns only what the others cannot know:

| Artifact | What it is | Role after this proposal |
| --- | --- | --- |
| `Connectivity` | the runtime protocol: a `Field` of integer indices with a `codomain`, which `field(conn)` / `Field.premap` dispatch on | unchanged. It unifies neighbor tables, Cartesian shifts and `as_offset` index fields, so embedded execution has one remap entry point. Essential. |
| `CartesianConnectivity` | the `Connectivity` behind `I + 1` and `I + 0.5`; carries the ADR 0026 index arithmetic | unchanged. The Cartesian counterpart of a bound table: it needs no declaration and no provider. Essential. |
| `NeighborTable` / `NdArrayConnectivityField` | the data: a 2-D table over `(Domain, Local)` with values in `Codomain` | unchanged; `check_neighbor_table` checks it against the declaration. Essential. |
| `NeighborTableType` (was `NeighborConnectivityType`) | the type of a table *bound to a declaration* | renamed and slimmed; see below |
| `ts.ShiftType` (was `ts.OffsetType`) | the frontend type of a shift *argument* in DSL code | renamed and re-fielded; see below |

`NeighborTableType` holds exactly the facts a declaration may leave open: element
`dtype`, the skip-value sentinel and `max_neighbors`; `domain` and `codomain` are
derived from the declaration. It is built where a table is bound
(`check_neighbor_table`, `offset_provider_to_type`) or given to `compile` in
place of a table, never authored next to the declaration.
A table alone cannot name its declaration — a sharer's table has the owner's domain
dims and a different codomain — so it is bound where both are known: by
`check_neighbor_table`, or by `offset_provider_to_type(provider, declarations)`,
which binds the table under each declaration's `offset_tag` to it. A
table bound under a name no declaration answers to (hand-written IR) still gets a
`NeighborTableType`; what falls back is its `connectivity` field, which then holds
the structural base `ConnectivityType` rather than a declaration, so `dtype`,
`skip_value` and `max_neighbors` survive for compilation to consume. That
structural type is also what `NeighborTable.__gt_type__()` returns and what types
general connectivity values such as the index field of `as_offset`. Below the
frontend the toolchain is called with the runtime provider only, so it types tables
structurally there; both forms give a backend the same domain, codomain, dtype, skip
value and count (ADR 0031).

`ts.ShiftType` is what `V2E`, `V2E[1]`, `I + 1`, `K + 0.5` and `as_offset(K, f)`
type as during FOAST deduction, and what the lowering reads to emit `OffsetLiteral`
/ `CartesianOffset`. Fields: `domain` (a tuple — one dimension for Cartesian shifts
and `V2E[i]`, two for `V2E`), `codomain`, and `tag` (`None` for untagged Cartesian
shifts), printed as `Shift[tag: E -> (V, V2E.Local)]`. It carries no counts, dtype
or skip value because the frontend never needs them, and it is gone once
`foast_to_gtir` has read its `tag`. The name avoids `ts.ConnectivityType`, which
`common` already uses; "shift" is the word this note, the frontend errors and users
use for `a(V2E)`. The iterator-level `it_ts.OffsetLiteralType` /
`it_ts.CartesianOffsetType` keep their names: they type IR literals.

### Sketch

```python
# ── dimensions (ADR 0030) ─────────────────────────────────────────────────
class DimensionMeta(type):
    @property
    def tag(cls) -> Tag:                       # identity, and the IR spelling
        return f"{cls.__module__}:{cls.__qualname__}"
    kind: DimensionKind
    def __eq__(cls, other): ...                # identity (one class per definition); `I == 5` -> Domain
    def __hash__(cls) -> int: ...              # identity
    def __add__(                               # I + 1, K + 0.5; a Cartesian axis only
        cls: type[AnyCartesianIndex], offset: int | float
    ) -> Connectivity: ...


class Index(metaclass=DimensionMeta):
    value: int                                 # an index along the dimension

type Dimension = type[Index]                   # PEP 695: `Dimension("I")` is not callable


class AnyCartesianIndex(Index):                # either cell class of a Cartesian axis;
    ...                                        #   only `D ± n` and `as_offset` need it —
    ...                                        #   `D == n` / `D < n` -> Domain stay on every
    ...                                        #   dimension (`concat_where` over CellDim)


class CartesianIndex(AnyCartesianIndex):
    ...                                        # a *declared* axis; `Staggered` takes these


class LocalIndex(Index):                       # a declaration base, not a dimension; kind is
    ...                                        #   LOCAL, a subclass with another kind is an
                                               #   error. A local dimension is plain: no owner,
                                               #   sharers, counts or size (ADR 0031)


class MultiIndex[D: Index, *Ls](tuple[D, *Ls]): ...                     # shape checked at runtime


# the TYPE_CHECKING form; at runtime each declared axis builds its partner
# class once, since a PEP 695 alias fails `issubclass` (ADR 0026)
class Staggered[D: CartesianIndex](AnyCartesianIndex): ...

Staggered[KDim]                                # KDim's derived partner;
                                               #   Staggered[Staggered[KDim]] is a type error


# ── connectivities (ADR 0031) ─────────────────────────────────────────────
@dataclass(frozen=True)
class ConnectivityRef:                         # interned; what the toolchain carries
    module: str; qualname: str
    domain: DimensionDefinition; codomain: DimensionDefinition; local: DimensionDefinition
    max_neighbors: int | None; min_neighbors: int | None
    owns_local: bool                           # property: `local` is `<qualname>.Local`
    offset_tag: Tag                            # property: local.tag if owns_local else tag


class ConnectivityMeta(type):
    tag: Tag                                   # the declaration's qualified name
    offset_tag: Tag                            # how the IR names it, see "Identity"
    domain: Dimension; codomain: Dimension     # read from the base subscription
    def __eq__(cls, other): ...                # equal ConnectivityRefs: same connectivity
    def __hash__(cls) -> int: ...              # from the ref
    def __call__(cls, *a, **kw) -> NoReturn: ...        # no instances
    def __getitem__(cls, item): ...            # V2E[1]: the frontend's neighbor selector in
                                               # embedded; NC[V, E] -> __class_getitem__
    # typed by `type_translation.from_value`: Shift[offset_tag: Codomain -> (Domain, Local)]


class NeighborConnectivity[Domain: Index, Codomain: Index](
    metaclass=ConnectivityMeta
):
    # every subclass declares `Local` (a nested class or a TypeAlias); it is
    # deliberately *not* annotated here, see "The local dimension"
    def __init_subclass__(cls, *, max_neighbors=None, min_neighbors=None): ...
    # builds the ConnectivityRef; writes nothing onto Local; the body holds Local only


def check_neighbor_table(connectivity, table_or_type) -> NeighborTableType: ...   # A6–A8 as one check


# ── user code ──────────────────────────────────────────────────────────────
class V(Index): ...                            # mesh locations: no index arithmetic and
class E(Index): ...                            #   no staggered partner
class C(Index): ...
class CE(Index): ...                           # flattened (cell, edge-of-cell) pairs

class KDim(CartesianIndex): ...                # a Cartesian axis: `KDim + 1`, Staggered[KDim]


class V2E(NeighborConnectivity[V, E], max_neighbors=6, min_neighbors=5):   # counts optional
    class Local(LocalIndex): ...                                     # explicit, always


class C2E(NeighborConnectivity[C, E]):
    class Local(LocalIndex): ...


class C2CE(NeighborConnectivity[C, CE]):       # a flattened sparse pattern:
    Local: typing.TypeAlias = C2E.Local        # shares C2E's neighbor axis


class LsqUnk(LocalIndex): ...                  # a local axis declared on its own


@field_operator
def op(a: Field[Dims[E], float]) -> Field[Dims[V], float]:
    return neighbor_sum(a(V2E), axis=V2E.Local) + a(V2E[0])


program(a, out=out, offset_provider={V2E: v2e_table})
a(as_offset(KDim, k_offsets))                 # was as_offset(Koff, ...)
```

Vocabulary: a declaration is a mapping from one index space to another —
`Domain` is the dimension it maps from (the dimension a remapped field lands
on), `Codomain` the dimension its entries point into. A bound table is a
field over `(Domain, Local)` with values in `Codomain`, i.e. the *table's*
domain is the declaration's domain extended by the local axis:
`table.domain.dims == (V2E.domain, V2E.Local)`. `FieldOffset.source`/`target`
obscured the direction (`source` was the codomain);
[[personal/havogt/dependent-local-dimensions/dependent-local-dimensions|dependent local dimensions]]
§3 uses `origin` for the same role, which is avoided here because `origin`
already names a buffer's origin in gt4py (`__gt_origin__`).

### Identity is the qualified Python name

A dimension's or connectivity's identity is its qualified Python name; its tag is
`f"{cls.__module__}:{cls.__qualname__}"` (except `Staggered[D]`, whose tag
embeds its base's full tag, rule 1; a connectivity is *named in the IR* by its
`offset_tag`, rule 7). Two dimensions are the same dimension iff their
`DimensionDefinition`s are equal, and then they are one class (rule 8), so the tag is a valid, unique IR string. This is
the point on which this note supersedes
[dimensions as types](https://github.com/GridTools/gt4py_knowledge/blob/main/content/archive/dimensions-as-types.md) and GridTools/gt4py#2844,
which chose `(name, kind)` value equality on the *unqualified* name plus an interning
registry so that the test tree's many independently declared `IDim`s stay
interchangeable; under it, same-named dimensions from two modules are one dimension.
The cost is that the many function-local dummy
dimensions in `tests/next_tests` move to module level. The consequences,
stated as rules:

1. **Two levels, and nothing is imported from a tag.** Classes are what the
   Python edge works on: user code, embedded execution and program calls. Below it, type
   specifications, the IR and the backends carry a `DimensionDefinition`, an immutable value
   equal to another one if all its fields are; `dimension_definition(cls)` is the only
   conversion. The class statement is the DSL form of one definition: each declaration
   defines exactly one, each definition has at most one class, and the class adds nothing to it (ADR 0030). `AxisLiteral` stores the definition, and its `value` (the tag) and `kind` are
   read-only properties of it. Details, and the `Staggered[D]` grammar: [[shared/connectivities-as-types/connectivities-as-types_identity|the identity appendix]].
2. **Dimensions are declared at module level, with a `class` statement.** `<locals>`
   in a qualname is rejected at class creation (for dimensions and connectivities): a
   tag is the qualified name, which must name one declaration. A plain call of the
   metaclass is rejected too, as a guard against accidents. A dimension subclasses
   exactly one of `Index`, `CartesianIndex` and (from #2907)
   `LocalIndex`, which are not dimensions themselves: deriving from another dimension or mixing in another class is a
   `TypeError`, a base class is rejected where a dimension is expected (a `Domain`
   over one is a `ValueError`), and `kind` cannot be changed after the declaration. The body
   of a dimension class is empty apart from a docstring and `kind`, since a class
   rebuilt from its definition has nothing else; that of a connectivity holds its `Local`
   and a docstring, since its `ConnectivityRef` is all the toolchain sees.
3. **A dimension pickles as its definition.** A `copyreg` reduction on the
   dimension metaclasses (`Staggered[D]` included) pickles every dimension class as
   its `DimensionDefinition`. Loading returns the class registered with that definition in
   the loading process (rule 8; no import), else a synthesized one
   (`common.synthesize_dimension`), which a later declaration of the dimension returns, so a dimension declared in an interactive
   `__main__` (REPL, notebook, `python -c`) reaches a compile worker like any other,
   with no special pickler in the process-pool runner. A connectivity
   declaration has no reducer: it pickles by reference, like any class, and the
   toolchain carries its `ConnectivityRef`, pickled by value, instead.
4. **Fingerprints are the `DimensionDefinition`.** A dimension is deconstructed as its definition
   only — qualified name, `kind`, whether it is a Cartesian axis and, for a staggered
   one, its base — so a synthesized class fingerprints like a declared one, a re-run
   cell reuses artifacts unless the definition changed, and redefining a dimension with
   another kind or axis level invalidates them. `base` cannot be flipped in place at
   all: `Staggered[K]` is built from `K` and its tag embeds the base tag, so a
   different base is a different dimension. The axis level is included because the
   frontend cache uses this fingerprint and index arithmetic depends on it. A connectivity
   declaration is fingerprinted by its `ConnectivityRef`: qualified name, the definitions of
   its domain, codomain and local dimension, and its counts. Either way the ADR 0023 cache invalidates on module renames.
5. **Codegen names need injective mangling.** `codegen_name(tag)` is a prefix
   escape (`_`→`_u`, `.`→`_d`, `:`→`_c`, `[`→`_l`, `]`→`_r`); the obvious alternative is
   not injective.
6. **Staggering is part of the dimension change.** The `_Staggered` name prefix
   needs a name→class lookup that qualified-name identity removes, so `Staggered[D]` is a
   real class and part of ADR 0030 (PR A), with its parameter bounded on a
   declared [Cartesian axis](#cartesian-axis-dimensions).

   Rules 3–6 in full — pickling, the fingerprint deconstructors, the exhaustive
   mangling test and the `_Staggered` history — are in [[shared/connectivities-as-types/connectivities-as-types_identity|the identity appendix]].
7. **The IR names a connectivity by its `offset_tag`.** That is its local
   dimension's tag when it *owns* the local dimension, i.e. declares it as its
   nested `Local` (`ConnectivityRef.owns_local`): shifts, reductions
   and sparse arguments then all find the table under **one** string, so the
   backends' A3/A4 lookups are correct without touching them. A connectivity
   *sharing* another one's local dimension, or *adopting* one declared on its own,
   is named by its own tag, since the local tag already names the owner's table
   and two adopters would collide on it; for that case the backends have
   a fallback lookup, `connectivity_key_over` (see *The local dimension*).
8. **One class per definition; dimension classes compare by identity.** The metaclass
   registers every dimension class by its `DimensionDefinition`, and a declaration whose
   definition is already registered returns the registered class, taking over only the new
   docstring. So a redefinition with an equal definition (a re-run cell, `importlib.reload`)
   and a class synthesized from the definition, before or after the declaration, *are* the
   original class: `I == J` is `I is J`, and `hash`, `isinstance`, `issubclass`, `match` and
   the `typing` caches agree with it. A dimension class lives as long as the process. ADR 0030
   rejects class identity without a registry (rejecting a re-run class in user code would
   need a separate check at every program call) and distinct classes that compare by
   definition (`is`, `isinstance` and `match` would still tell equal dimensions apart). `==` builds a
   `Domain` only for an *integral* right operand — `I == 5` (ADR 22). A `Domain` is a non-empty `Sequence`, hence truthy, so a container that
   mixes integers and dimension classes misbehaves: `I in [5]` is `True` and
   `[3, 4].count(I) == 2`. The hazard is inherited from `main` and out of scope here;
   a raising `Domain.__bool__` would be a separate change, after a check of the
   `if domain:` call sites, where truthiness today means "has a dimension".
   Offset providers hold declarations (tag strings only at the IR-level hooks),
   and a `str` compares unequal to a class, so they are not affected.
9. **Declarations compare by `ConnectivityRef`**; `hash` and the fingerprint follow.
   Unlike dimensions (rule 8) there is no registry: a re-run declaration is a new class,
   equal to the old one if its ref is. A declaration re-run unchanged (a
   notebook cell) is the same connectivity; one re-run with other dimensions or
   counts is a different one, so artifacts compiled for the old one are not reused.
   Two different declarations under one `offset_tag` in a program are an error, as
   are two different dimension definitions with one tag.

### Cartesian axis dimensions

A **Cartesian axis** is an index space with integer index arithmetic and
exactly one staggered partner — the dimensions `CartesianConnectivity` acts
on. One axis of a Cartesian grid is a 1-dimensional CW complex and has exactly
two cell classes; a declared axis and its `Staggered[·]` name those two, and
`Staggered` is the involution that swaps them. The types do not fix which class
has degree 0. In more than one dimension the grid is the product complex of its
axes, so a cell class is one bit per axis and `Dims[...]` *is* that bit vector —
finer than a form degree, and the reason mesh locations are separate classes
instead: a per-axis bit exists exactly when the complex factors as a product.

Two facts shape the hierarchy. A staggered dimension **is itself** a Cartesian
axis — the other cell class of the same complex — so the asymmetry between `D`
and `Staggered[D]` is *declarational*, not semantic: one is written by the user,
the other derived, and there is exactly one partner to derive. And `Staggered[D]`
needs no orientation data, because a product of intervals is canonically
oriented per axis.

That derivation, the alignment convention and its antisymmetry, why extents are
declared rather than derived, and the per-declaration axis-versus-mesh-location
decision are in [[shared/connectivities-as-types/connectivities-as-types_staggering|the staggering appendix]]; its external
corroboration is in [[shared/connectivities-as-types/connectivities-as-types_conventions|the conventions appendix]].

Hence three new classes, all *below* `Index`, so that no
`type[Index]` annotation in the tree changes and `LocalIndex`
keeps its position:

```
Index                                     # the root; the tree's annotations say this
├── AnyCartesianIndex                     # a cell class of a Cartesian axis
│   ├── CartesianIndex                    # ← declared; what users subclass
│   └── Staggered[D: CartesianIndex]      # derived
├── LocalIndex                            # a neighbor index; not an axis
└── (direct subclasses)                   # mesh locations V/E/C, and index spaces
                                          #   with no geometry (tracer, ensemble)
```

Four checks the tree performs at runtime, or not at all, become static:

| Rejected | Today | With `CartesianIndex` |
| --- | --- | --- |
| `Staggered[Staggered[K]]` | runtime `TypeError` | static, at the bound |
| `Staggered[V2E.Local]` | runtime `TypeError` | static, at the bound |
| `Staggered[C]` — no half-cells on an unstructured mesh | nothing rejects it | static, at the bound |
| `C + 1`, `V2E.Local + 1` — index arithmetic off an axis | runtime `kind` check, or a late failure | static, via `DimensionMeta.__add__`'s self-type |

The last row is enforced **both** statically and at runtime, as `Staggered[C]` is:
`DimensionMeta.__add__` and `__sub__` carry the self-type
`cls: type[AnyCartesianIndex]` and also raise `TypeError` for anything else, and
FOAST rejects `C + 1` in DSL code with a `DSLError`. `as_offset(dim, field)` is
restricted the same way, typed `dim: type[AnyCartesianIndex]` so that a
staggered partner is still accepted, raising a `DSLError` in a field operator and a
`TypeError` in embedded execution (PR C, where `as_offset(dim, field)` lands). Only
`+`/`-` and `as_offset` are restricted — comparison still builds a `Domain` on any
dimension, which `concat_where` needs over `CellDim`/`EdgeDim`. Hand-written
iterator IR is unchecked.
The self-type costs two definition-site suppressions, one per checker; P4 of
[`staggered_probe.py`](staggered_probe.py) pins it down and
[[shared/connectivities-as-types/connectivities-as-types_typing|the typing appendix]] records both diagnostics.

`kind` **should shrink.** It carries four jobs today: `LOCAL` marks a neighbor axis;
`order_dimensions` sorts by `(kind, as_non_staggered(dim).value)`, so it decides
memory layout order (constraint F4; #2899 sorts by
kind rank, then base qualname, then base tag, so the module only breaks ties between equal qualnames); `order_dimensions` also uses it to enforce
at most one `LOCAL` dimension; and `VERTICAL` names the scan axis and, by
convention, the undecomposed one. The first stays a `kind` fact (ADR 0031): a
dimension is local iff its `kind` is `LOCAL`, because a class synthesized from a
definition, in a process with no declared class for it, cannot subclass the user's `LocalIndex`, so localness has to be data on
the definition, and the kind already is. `LocalIndex` is a shorthand for it; a
subclass with another `kind=` is a `TypeError`. What could still leave `kind` is the layout key and the "vertical"
role, which belong to the field and to the program respectively — see
[Open questions](#open-questions--follow-ups).


### `Staggered[D]`

A staggered dimension sits at the **half-integer positions** of a base
dimension (ADR 0026): `Staggered[K](0)` is the point half a cell *below*
`K(0)`. Cell- and edge-located fields on a Cartesian grid then carry
different dimensions and cannot be combined by accident. The semantics of
ADR 0026 — the position convention, the shift rule and the backend treatment
— are unchanged; what changes is the *encoding*, from a reserved `_Staggered`
prefix on the dimension name to a class, whose parameter is the declared axis
of [Cartesian axis dimensions](#cartesian-axis-dimensions).

- **Runtime representation.** `Staggered[K]` is a real class, built once when
  `K` is declared and kept on it, so `Staggered[K]` always returns the same class
  without a global cache. `Staggered[K]`'s only base is `Staggered`,
  which derives from `AnyCartesianIndex` — so it is an axis by inheritance and
  deliberately *not* a subclass of `K`, so a `Field[Dims[Staggered[K]]]` is
  rejected where a `Field[Dims[K]]` is required; it has `base = K` and `K`'s
  kind. Staggering anything that is not a declared `CartesianIndex` — a local
  dimension, a mesh location, an already-staggered class — and subclassing a
  staggered class directly are `TypeError`s. A PEP 695 generic cannot serve
  here — it would be a `typing` alias, failing `issubclass` and eve's
  `type[...]` validation — but under `TYPE_CHECKING` `Staggered` *is* declared
  as one, so mypy and pyright accept `Staggered[K]` in annotations and in
  `Field[Dims[Staggered[K]], float]`. `is_staggered`, `flip_staggered` and
  `as_non_staggered` keep their meaning and read `base`.
- **Doubly staggered dimensions are unrepresentable, statically.** The
  `TYPE_CHECKING` declaration is `class Staggered[D: CartesianIndex](AnyCartesianIndex)`,
  and `Staggered[K]` is an `AnyCartesianIndex` but not a `CartesianIndex`, so
  `Staggered[Staggered[K]]` is a `[type-var]` error for both checkers rather
  than only a runtime `TypeError` — as are `Staggered[V2E.Local]` and
  `Staggered[C]`. Because the extra levels sit below `Index`,
  `Staggered[K]` stays an `Index` and no annotation widens; verified in
  [`staggered_probe.py`](staggered_probe.py). Nothing stronger is claimed. The
  equation `Staggered[Staggered[K]] = K` is semantically right — `Staggered` is
  an involution on the two cell *classes*, a different operation from composing
  two half-integer shifts (which lands on `K` one cell over, not on the same
  index) — but Python typing has no type-level reduction, so `Field[Dims[K]]` and a hypothetical
  `Field[Dims[Staggered[Staggered[K]]]]` would be mutually incompatible nominal
  types. Making the nested form unrepresentable sidesteps the equation instead
  of asserting it.
- **Embedded.** `K + 0.5` builds, through `connectivity_for_cartesian_shift`,
  a `CartesianConnectivity` whose codomain is `flip_staggered(K)`, with the
  `+1` index correction the position convention requires when shifting *out
  of* an unstaggered dimension: `K + 0.5` maps `K(i)` to `Staggered[K](i+1)`
  (position `i+½`), `Staggered[K] + 0.5` maps `Staggered[K](i)` to `K(i)`.
  The frontend accepts only integer and half-integer literal offsets,
  computes the shift on definitions (`cartesian_shift`) and types it as an `OffsetType`
  at type-deduction time; statically,
  `K + 0.5` is a plain `Connectivity`. `check_dims` rejects a dimension and
  its staggered counterpart in one field or domain, and `order_dimensions`
  orders by the base, so a staggered field has the layout of its base.
- **IR, serialization and fingerprints.** The tag is
  `gt4py.next.common.dimensions:Staggered[<base tag>]` (the module where `Staggered`
  is declared) — the one tag that is not a qualified name. Its grammar, pickling
  and fingerprinting through the base are in [[shared/connectivities-as-types/connectivities-as-types_identity|the identity appendix]].
- **Backends.** gtfn emits the staggered tag as a C++ alias of its base tag
  (in `_collect_tag_definitions`), since its shift primitive can offset along an
  axis but not rename it. DaCe names map variables by the base
  (`as_non_staggered` in `get_map_variable`), so map fusion sees one
  iteration space for a field and its staggered counterpart.

[[personal/havogt/dimension-generic-fields/dimension-generic-fields|Generic dimensions and statically typed staggering]]
Part II proposed this `Staggered[D]` shape and the root/user split that makes the
doubly staggered type unrepresentable. What differs here, and the constraint
reserving `dual` for the full Hodge dual, are in [[shared/connectivities-as-types/connectivities-as-types_staggering|the staggering appendix]].

### Binding model

The connectivity *type* conceptually depends on the *table*: two different
tables assign different neighbors to the same domain element. The model:

- The class `V2E` is a **declaration**. Its static part — `V2E.domain`,
  `V2E.codomain`, `V2E.Local`, and *optionally* the counts `max_neighbors` /
  `min_neighbors` (class keywords, kept in its `ConnectivityRef`; the local
  dimension carries none) — is what compilation sees. Declared counts are a constraint on the table; undeclared
  ones are simply taken from the bound table's `NeighborTableType` when
  a variant is compiled. Binding never writes anything back to the class.
- Why the counts are not static-only. Two in-tree and in-ICON facts: the
  arity of the same connectivity varies per mesh (`fvm_nabla_setup.py` sizes
  `V2E` from the atlas mesh), and skip-value presence is
  *configuration*-dependent in ICON (`icon.py:130`: pentagon offsets have skip
  values on the icosahedron but not on the torus), so a static `min_neighbors`
  would force duplicate classes or always-on skip handling.
- **One table per declaration per binding context.** A binding context is
  one program or field-operator call, one `compile`, or one embedded
  context. Within it, the provider `{V2E: table}` binds exactly one table to
  `V2E` — the dict makes this structural, and `as_tag_keyed_offset_provider`
  rejects two keys with one offset tag. Across contexts the same declaration may be bound to different
  tables: tests bind several meshes per process, ICON runs the same
  declarations on the torus and the icosahedron, and this is what lets one
  compiled program serve many meshes. The one relaxation is at the
  local-dimension level: connectivities that *share* a local dimension bind
  several tables over one local axis in one context, subject to the
  consistency checks below.
- **Normalized at the entry points.** `as_tag_keyed_offset_provider`
  rewrites the provider to the form the IR uses, keyed by `offset_tag`. The
  user entry points — `Program.__call__`, `FieldOperator.__call__`,
  `FieldOperatorFromFoast.__call__`, `compile` and
  `CompilationOptions.connectivities` — are *strict*: they take declaration
  keys only and reject every string key and every dimension key (`V2E.Local`)
  with a `TypeError` pointing to `{V2E: table}`. A name such as `"V2E"` is the
  spelling of the removed `FieldOffset`, and a tag is never resolved to its
  declaration (nothing is imported from a tag), so its table could not be
  checked. The IR-level hooks — `embedded.context.update`, the iterator
  `fendef` and DaCe `get_sdfg_conn_args` — are not strict: hand-written IR
  names its offsets itself, so they take a string key as a tag and do not
  check its table; declaration keys they normalize and check like the frontend.
  Lowering, the backends and the compiled-program cache keep seeing
  tag-keyed providers — like hand-written IR — so the backends' accesses *by
  connectivity tag* are unchanged; those keyed by a *local dimension*
  (reductions, sparse and list arguments) find the table through
  `connectivity_key_over`.
- **Checked where declarations meet.** A declaration does not know the others,
  so they are checked where tables are bound to them, at the entry points
  (next bullet), and when the frontend lowers a program (`past_to_gtir`): it
  calls `offset_provider_to_type(provider, declarations)` with the declarations
  the program references — the `NeighborConnectivity` classes among its closure
  variables, collected through the field operators it calls, and those reached
  through a module or another namespace (`a(mesh.V2E)`). That checks the table
  under each declaration's `offset_tag` with `check_neighbor_table`, rejects two
  different declarations under one `offset_tag`, and requires declarations over one
  local dimension to have one domain and equal declared counts. For every local
  dimension, with or without declarations, `check_shared_local_dimensions` requires
  the tables over it to have the same domain, width and, all or none, skip values;
  `connectivity_key_over` runs it for the one dimension it looks up. Where the
  skip values are is compared only where a program is compiled (next bullet).
- **Validated at the boundary.** Where a provider has declaration keys, every
  entry point, embedded execution included, checks each table against its
  declaration with `check_neighbor_table` — the domain `(Domain, Local)` and the
  codomain compared by their definitions, an integral dtype, `max_neighbors` equal to the table's width
  and `min_neighbors` not above it if declared, and — only when `min_neighbors`
  is declared — that the table has a skip value iff `min_neighbors <` its width
  — and the tables over one local dimension against each other with
  `check_shared_local_dimensions`. Skip values are judged on the table's *type*:
  the number of valid neighbors per row is never counted. These checks read only
  metadata (domain, dtype, skip value, shape), so they are valid on `jax.jit` and
  `torch.compile` tracers. The result is remembered per set of bound tables,
  keyed by each declaration's ref and the `id` of its table; a failure is not
  remembered. The memo holds the tables weakly, so a table freed and replaced by
  another at the same address is checked anew, and it is thread-safe. A repeated
  call still normalizes the keys and builds the memo key, which ADR 0031 puts at
  about half a microsecond per entry (some 15 µs for 30 connectivities, against
  about 4 µs to hash the compiled-program cache key). Reading the tables' data —
  whether tables sharing a local dimension have their skip values at the same
  positions, `check_shared_skip_positions` — happens only where a program is
  compiled, once per compiled variant and on the device the tables live on, never
  on the call path nor on traced tables. Table types given to `compile` in place
  of the tables are keyed and checked the same way; compiling a variant from
  types alone is not supported yet.
- The class never holds data; the table crosses process boundaries as it did.

### The local dimension

- `V2E.Local` **must be given explicitly** in the class body — a nested
  `class Local(LocalIndex): ...`, or an existing local dimension to
  adopt or share (below); `__init_subclass__` verifies it (a missing `Local`
  is a `TypeError`) and builds the declaration's `ConnectivityRef`; nothing is
  written onto `Local`. There is no generated form. This
  is settled by running both checkers on
  [`typing_probe.py`](typing_probe.py): an explicitly
  declared nested `Local` is a real, distinct type under mypy `--strict` and
  pyright (`Field[V, V_E2E.Local]` vs `Field[V, E_V2V.Local]`, differing only
  in the local dimension, is an `arg-type` error, probe P1b), while a `Local`
  generated in `__init_subclass__` and
  annotated `ClassVar[type[LocalIndex]]` on the base is rejected by
  both as *not valid as a type* — the very error class ADR 0030 exists to
  remove. Two lines per connectivity buy a real type; ICON4Py has 14
  neighbor declarations. Its tag is `<declaration tag>.Local`, unique by construction.
- `Local` is **not** passed through the base subscription
  (`NeighborConnectivity[V, "V2E.Local", E]`): mypy accepts that string
  forward reference, pyright reports `Class definition for "V2E" depends on
  itself`. `__init_subclass__` reads it from the class body instead.
- **`Local` is annotated nowhere**, and an adopted or shared `Local` must be a
  `TypeAlias`. Both are forced by what mypy and pyright accept in an annotation
  position; [[shared/connectivities-as-types/connectivities-as-types_typing|the typing appendix]] has the diagnostics, and
  [`typing_probe.py`](typing_probe.py) the probes.
- `max_neighbors` / `min_neighbors` are class keywords, like `kind` on a
  dimension, and optional (see Binding model). They are *not* type
  parameters: Python has no integer-valued type parameters, and nothing
  static needs the count — what must be in the type is *which* local
  dimension.
- **A local dimension is a plain dimension** (ADR 0031): it records no owner, no
  sharers, no counts and no size, since a class rebuilt from its definition would lose
  them. A declaration *owns* the `Local` nested in it; one that *shares*
  another's (`Local: TypeAlias = C2E.Local`) or *adopts* one declared on its own
  (`Local: TypeAlias = LsqCoeff`) is named by its own tag (Identity, rule 7).
  Connectivities over one local dimension must have the same domain and neighbor
  structure (count, and skip values at the same positions); their codomains are
  free. This is checked where declarations meet (Binding model), not when they are
  declared.
- **`DimensionKind.LOCAL` stays.** `LocalIndex` is a shorthand for it, not
  the test: a dimension is local iff its `kind` is `LOCAL`, so a
  `Index, kind=LOCAL` class, a `DimensionDefinition` and a stand-in synthesized
  from it are local too. Localness as a class is a rejected alternative in ADR
  0031, since a class synthesized where no declared one exists cannot subclass the user's base classes.
- **Local dimensions declared on their own** exist: `class LsqUnk(LocalIndex)`
  indexes no table, has no size of its own, and never appears in the provider —
  unless a connectivity adopts it. ICON4Py needs this today: `LsqUnkDim` (`dimension.py:18`,
  LOCAL kind, "number of least-squares unknowns") is the middle axis of a
  coefficient field over `(CellDim, LsqUnkDim, C2E2CDim)` and indexes no
  table; `RBFDimension` is an enum of stencil sizes that plays the same role.
  Such axes want the *storage and layout* treatment of a sparse dimension,
  not a connectivity; declaring them non-LOCAL instead would make them domain
  dimensions requiring a range in every program domain and would change
  ICON4Py's memory layout for those fields. (Backend support for sparse fields
  over such an axis *other than* a constant list is not part of the stack:
  such a field still needs some bound table over its axis.)
- `_CONST_DIM` is replaced by a private `_ConstListDim` in each backend that needs
  one (iterator embedded and the DaCe lowering), an `Index` of kind `LOCAL`. It
  indexes no table and is never in a provider. (Type inference still
  represents a constant list as `ListType(offset_type=None)`.)
- `neighbor_sum(..., axis=V2E.Local)` — the local axis stays **explicit**.
  `axis=V2E` as sugar is deliberately not offered; it would blur the two
  concepts the design separates. Passing it is a type error in DSL code.

### `MultiIndex`

- `MultiIndex(Vertex(3), V2E.Local(2))` is a position in the product
  of a primary and local dimensions. It is a `tuple` subclass, so it indexes a
  field or a table directly (`v2e_table[position]`, a 0-d field), and compares
  and hashes like the plain tuple; `pickle` and `copy` keep it a
  `MultiIndex`, tuple operations such as slicing do not. It is a
  user-facing typed index; nothing in the toolchain requires it.
- `*Ls` is unconstrained because `TypeVarTuple` cannot carry a bound, so the
  constructor checks only the shape at runtime, by `kind`: one non-local index,
  then *at least one* local index. It does not check that a local dimension
  runs over the neighbors of the primary one, so
  `MultiIndex(Edge(1), V2E.Local(1))` is accepted: a local dimension
  does not know the connectivities that index it, and finding the declaration
  around a nested `Local` by its qualified name would miss shared and adopted
  local dimensions and go stale when the declaration is redefined (ADR 0031).
- It is a position in a *table*, not in a declaration: a declaration is not a
  `Connectivity` and cannot be indexed.
- The iterator-level embedded execution keys its positions by `DimensionDefinition`
  instead of tag strings, as the IR and the table types name dimensions, and
  converts the dimension classes of fields and domains where they meet a
  position. Positions match on the full definition, `kind` and Cartesian-axis flag
  included, not only on the tag. It steps along a local dimension with an
  explicit `SparseAxis(definition)`, which replaces `SparseTag`; named offsets still
  arrive as offset tags and find their tables in the tag-keyed provider.

### Effect per layer

| Layer | Before | After |
| --- | --- | --- |
| Frontend declaration | `Dimension(LOCAL)` + `FieldOffset` + provider key | one class |
| Frontend types | `ts.OffsetType(source, target)`, tag dropped | `ts.ShiftType(codomain, domain, tag)` from the declaration's `ConnectivityRef` (`type_translation.from_value`), `tag` set to `offset_tag`; `V2E.Local` in DSL code types as the local dimension |
| FOAST → GTIR | shift tag = **Python variable name** | tag = `offset_tag`; the variable name is irrelevant (GridTools/gt4py#2898) |
| ITIR | `OffsetLiteral(str)` + dict lookup; `AxisLiteral(value, kind)` | `OffsetLiteral(offset_tag)`, unchanged node; `AxisLiteral(dim: DimensionDefinition)`, with `value` and `kind` derived |
| ITIR types | `ListType.offset_type: Dimension` | unchanged (already the local dim) |
| Embedded field | `get_offset(provider, axis.value)` | table over the local dimension (`connectivity_key_over`); `V2E[i]` through a neighbor selector the frontend registers |
| Embedded iterator | positions keyed by name strings; `SparseTag` | positions keyed by `DimensionDefinition`; `SparseAxis(definition)` |
| gtfn | `dim.value` lookups; `TagDefinition` per tag and per `neighbor_dim` | still a `TagDefinition` per offset tag (and per differing `neighbor_dim`, i.e. for sharers), named by `codegen_name(tag)`; sparse-argument lookups through `connectivity_key_over` |
| DaCe | ~10 `offset_type.value` lookups; `Dimension(offset, LOCAL)` synthesized | `codegen_name` for array/symbol names; `connectivity_key_over`; a local dimension sized from its own table (`local_dimension_size`); no synthesis |
| roundtrip backend | emits `gtx.Dimension("<name>")` / `offset("<tag>")` as source text | declares each axis itself, `<mangled> = common.synthesize_dimension(DimensionDefinition(...))`, which is the class of the call's fields, and emits `<mangled> = offset("<tag>")` for offsets |
| Provider | `Mapping[str, NeighborTable]`; `offset_provider_type: Mapping[str, NeighborConnectivityType]` | public: `{V2E: table}`, or table types in place of the tables, `compile(offset_provider={V2E: NeighborTableType(...)})` (`TableTypesLike`, normalized to `TableTypes = Mapping[Tag, NeighborTableType]`), keyed by declarations only (the type stays `Mapping[Any, …]`); internal: keyed by `offset_tag`, normalized at the entry points; no deprecation window (a migration script for ICON4Py instead) |

### What it deletes

`FieldOffset` (both forms) and its export; string provider keys at the user
entry points (names and tags alike); the `_Staggered` prefix and its string sniffing
(replaced by the `Staggered[D]` class and a small `<owner>[<base>]` tag
grammar); `_CONST_DIM` as a magic name; the separate `value` and `kind` fields of `AxisLiteral`;
`SparseTag`; `NamedIndex` and the dimension half of the mypy plugin; and the
convention that `V2EDim = Dimension("V2E", LOCAL)` must sit next to
`V2E = FieldOffset("V2E", ...)`; the names `ts.OffsetType` (now
`ts.ShiftType`, with `domain`/`codomain` instead of the inverted
`source`/`target`), `NeighborConnectivityType` (now `NeighborTableType`) and
the parameter `offset_provider_type` (now `table_types`).

**Kept** (the concepts, not always the names — `ts.ShiftType` is the renamed and
re-fielded `ts.OffsetType`): the frontend shift type and the runtime
connectivity objects (see
[What stays, and why](#what-stays-and-why)); `iterator.runtime.offset("...")`
(the iterator-level API names offsets by string, like the IR); and
string-keyed providers *below* the entry points and at the IR-level hooks; `DimensionKind.LOCAL`, which
marks a local dimension (ADR 0031).

The Cartesian `FieldOffset` goes together with the unstructured one:
Cartesian shifts were already `Dim + i`, and `as_offset` takes the
dimension, `as_offset(KDim, field)`.


## Alternatives considered

Nine alternatives are recorded in [[shared/connectivities-as-types/connectivities-as-types_alternatives|the alternatives appendix]],
two more on the spelling of `Local` in [[shared/connectivities-as-types/connectivities-as-types_typing|the typing appendix]] §4, and the
six concerning the axis levels and `Staggered[D]` in
[[shared/connectivities-as-types/connectivities-as-types_staggering|the staggering appendix]] §6. The three a reviewer is most likely to
raise, with why each loses:

- **Keep every concept and fix only which string wins.** It enforces the tangle
  instead of removing it; no concept goes away.
- **`(name, kind)` value equality with an interning registry.** Same-named
  dimensions declared in two modules become interchangeable, it needs a name-keyed
  registry, and it cannot give a nested `V2E.Local` a unique name.
- **Static-only `max_neighbors` / `min_neighbors`.** Counts are not known statically:
  `fvm_nabla_setup.py` sizes `V2E` from the atlas mesh and ICON's skip values are
  configuration-dependent, so a static count forces duplicate classes or always-on
  skip handling.

## Relation to gt4py ADRs

- **ADR 0019 (Connectivities).** The part naming `FieldOffset` as the frontend
  identifier is superseded by ADR 0031; the `Connectivity` / `NeighborTable` /
  `ConnectivityType` vocabulary is kept ([What stays](#what-stays-and-why)).
- **ADR 0026 (Staggered dimensions).** Its encoding is superseded by
  `Staggered[D]` ([above](#staggeredd)); its semantics are unchanged, and
  [Cartesian axis dimensions](#cartesian-axis-dimensions) states the structure they encode.
- **ADR 0030 (Dimensions as nominal types)** and **ADR 0031 (Connectivities
  as types)** record this design in the gt4py tree.
- **ADR 0023 (build cache).** Fingerprints depend on qualified names, so the
  cache invalidates on module renames (Identity, rule 4).

## Open questions / follow-ups

Items **1, 2, 5, 6 and 9** are genuinely open and are what this note puts to a
reviewer. Items 3, 4, 7 and 8 are recorded as settled or deliberately out of scope,
with the reasoning, so that a later reader does not reopen them.

1. **Naming.** `NeighborConnectivity[Domain, Codomain]`, `Local`,
   `max_neighbors` / `min_neighbors`, and `offset_tag` for the IR name.
   Convergence with
   [[personal/havogt/dependent-local-dimensions/dependent-local-dimensions|dependent local dimensions]]
   (`Dim`, `has_skip_values`, `source_dim`/`neighbor_dim`) is still to be
   discussed on the PRs; the names become public API in PR B.
2. **The mesh proposal.**
   [[personal/havogt/mesh-and-first-class-halos/mesh-and-first-class-halos|A mesh concept with
   first-class halos]] keeps `Koff`/`LsqUnkDim` outside the Mesh object and
   replaces the same `offset_provider` dict this note re-types. The two are
   compatible if the Mesh binds typed connectivity classes to tables, but
   that has to be said in one of the two documents, and the multi-table case
   (halo variants, rewritten `keep_skip_values` tables, several meshes in one
   process) is addressed by neither yet.
3. **Closure variable resolution.** The N2 leak (Python variable name
   becoming the IR tag) is fixed in `foast_to_gtir` (GridTools/gt4py#2898); the resolution
   mechanism of
   [[personal/havogt/closure-variable-resolution|Closure variable resolution]]
   would be its natural home.
4. **Chain proposals.** Their static encodings need rewriting to `C.Local`
   ([[shared/connectivities-as-types/connectivities-as-types_typing#3-relation-to-localv2e|typing appendix]] §3).
5. **Parameterizing the alignment.** A per-axis `stagger=` class keyword would
   remove the one cosmetic cost of choosing which member of a pair to declare. It
   has to be static — it changes the integer correction
   `connectivity_for_cartesian_shift` bakes in, hence the emitted stencil — and it
   would have to be a field of `DimensionDefinition`, hence of the fingerprint, which rule 4 now
   establishes as a pattern rather than an obstacle. See
   [[shared/connectivities-as-types/connectivities-as-types_staggering|the staggering appendix]].
   Not in this stack.
6. **`kind`'s other two jobs.** Besides marking a local dimension (`LOCAL` stays,
   ADR 0031), `kind` is a layout sort key and a name for the scan axis — properties
   of the field and of the program, not of the dimension. Every candidate *addition* belongs to the
   grid, the program or the range, so `kind` should shrink rather than grow. The
   argument is in [[shared/connectivities-as-types/connectivities-as-types_staggering|the staggering appendix]] §7, and SGRID's
   treatment of the vertical is external evidence for it
   ([[shared/connectivities-as-types/connectivities-as-types_conventions#d-external-evidence-for-open-question-6|conventions appendix]]
   §4d).
7. **A cell `degree` on the axis.** Left out because **nothing consumes it** until
   an exterior-calculus surface exists; a static `degree=0|1` is itself perfectly
   well defined. The axis is the infinite integer line (ADR 0030); a `Domain` selects
   a bounded range of it, and periodicity is a wrap-around rule of the grid, not of
   the dimension. The ranges do *not* substitute for a degree: on a periodic grid both
   classes can be `[0, n)` under either assignment and halo padding makes the widths
   arbitrary, so degree is not inferable from extents in general. The dependency
   runs the other way — *deriving extents* needs the degree plus the grid's
   wrap-around and halo policy. A degree is *canonical* for
   a mesh location and only *declarational* for an axis, so it belongs on the
   `LocationIndex` of the next item; see [[shared/connectivities-as-types/connectivities-as-types_staggering|the staggering appendix]]
   and [[shared/connectivities-as-types/connectivities-as-types_conventions|conventions]] §4a.
8. **A `LocationIndex` level for mesh locations.** `V`, `E`, `C` stay direct
   `Index` subclasses, so "a primary, non-local dimension" is still not a
   type. UGRID supplies the vocabulary and the degrees
   ([[shared/connectivities-as-types/connectivities-as-types_conventions|conventions appendix]] §4a). Out of scope here.
9. **The index origin of a bound table.** The stack assumes **0-based** tables and
   says so nowhere: `NeighborTableType` carries no `start_index`, the loader performs
   no rebase, and nothing validates entries against a codomain range. UGRID, by
   contrast, standardizes `start_index` ∈ {0, 1}, and ICON4Py's tables come from
   Fortran. So the open question is not whether to validate but whether to *record*
   the assumption — a `start_index` field, or a documented 0-based requirement plus a
   rebase in the loader. Validating against a codomain *range* is a separate and
   larger change: a codomain is a dimension class and carries no range,
   `check_neighbor_table` receives only a declaration and a table or type, and its
   type-only path (table types in place of tables) has no entries to inspect. That would need a target
   range supplied at binding time and a value-carrying table ([[shared/connectivities-as-types/connectivities-as-types_conventions|conventions appendix]] §4b).

## Implementation

GridTools/gt4py#2898 (merged 2026-09-23) fixed the N2 leak first: unstructured
shifts lower with the offset's own tag, shift lowering is type-driven so
module-qualified offsets (`a(mod.V2E)`) work, and a regression matrix
{shift, `neighbor_sum`} × {tag ≠ variable name, tag ≠ local-dimension name}
guards it. The rest is a stack of four GridTools/gt4py PRs, each meant to be
green in CI on its own and based on the previous one, #2899 on `main`. Five preparation PRs, now squash-merged into `main`, came first, in order:
GridTools/gt4py#3091 (`connectivities-as-types-0-common-cleanups`: readable infinite
ranges, the printed-IR round trip and the `cartesian_shift` helper), GridTools/gt4py#3087
(`connectivities-as-types-1-preparation`: open bounds for named slices), GridTools/gt4py#3088
(`connectivities-as-types-1b-mechanical-renames`: `NamedRange` → `DimensionRange`),
GridTools/gt4py#3092 (`connectivities-as-types-dace-preparation`: connectivity keys for
the DaCe bindings) and GridTools/gt4py#3097 (`connectivities-as-types-1c-index-names`:
`NamedIndex` → `Index`, `DimensionRange` → `IndexRange`, `FiniteDimensionRange` →
`FiniteIndexRange`, `DimensionSlice` → `IndexSlice` and `dimension_range()` → `index_range()`).
The four PRs of the stack are all re-implemented on #2899. This note follows #2899 at `dc4f30d16`
and the PRs above it at #2907 `6ca07d138`, #2910 `b31f0a292` and #2912 `e0d76fdf3`:

| PR | Branch | What |
| --- | --- | --- |
| A: GridTools/gt4py#2899 | `connectivities-as-types-2-dimension-classes` | `feat[next]`: a concrete dimension is a class identified by its qualified name (ADR 0030); `DimensionDefinition` values below the frontend, also in `AxisLiteral`, so nothing is imported from a tag; `codegen_name`; `CartesianIndex` / `AnyCartesianIndex` (both exported from `gtx`) and `Staggered[D: CartesianIndex]`, with `__add__`/`__sub__` restricted to an axis statically and at runtime; `Dimension.at`; one class per definition (a registry: a redeclaration returns the registered class), compared by identity and pickled as definitions (`synthesize_dimension`); a dimension subclasses exactly one of `Index` and `CartesianIndex`, and its `kind` is fixed at declaration; the point type (`NamedIndex`, then `Index` after #3097) and the dimension half of the mypy plugin removed, a point being an instance such as `KDim(3)`; `DimensionIndex` → `Index`, `CartesianAxisIndex` → `CartesianIndex` and `DimensionSelection` → `IndexSelection` after #3097; mypy typing case `cartesian_axis_levels`; a private `_ConstListDim` per backend (still of kind `LOCAL`) replaces the `_CONST_DIM` aliases; offset tag = local dimension tag = provider key in the tree |
| B: GridTools/gt4py#2907 | `connectivities-as-types-3-neighbor-connectivity` | `feat[next]`, additive (`FieldOffset` and string-keyed providers keep working): `NeighborConnectivity[Domain, Codomain]` with the counts on the declaration and its `ConnectivityRef`, by which declarations compare, hash and are fingerprinted; `LocalIndex`, a shorthand for kind `LOCAL` (which stays); owner and sharers by nesting, `offset_tag`; `check_neighbor_table`, `local_dimension_of`; programs check their tables against the declarations they reference, also through a module (`mesh.V2E`), and tables over one local dimension must agree in structure on every backend; `connectivity_key_over`, DaCe `local_dimension_size`; `NeighborTableType`, `TableTypes` and `ts.ShiftType`; pyright in the typing nox session; ADR 0031 |
| C: GridTools/gt4py#2910 | `connectivities-as-types-6-class-keyed-providers` | `feat[next]!`: the tree and docs declare connectivities as classes; offset providers keyed by declarations, strict at the user entry points (every string and dimension key rejected), tag-keyed at the IR-level hooks; tables checked against their declarations at every entry point, embedded included, from metadata only, with a thread-safe memo; skip positions over a shared local dimension compared where a program is compiled (`check_shared_skip_positions`); `FieldOffset` removed; `as_offset(dim, field)` restricted to a Cartesian axis; `table_types` replaces `offset_provider_type`; migration script, which also maps `NamedRange`/`DimensionRange` → `IndexRange`, `FiniteNamedRange`/`FiniteDimensionRange` → `FiniteIndexRange` and `NamedSlice`/`DimensionSlice` → `IndexSlice`, reports uses of the removed `NamedIndex`, and declares dimensions with `Index`, `CartesianIndex` and `LocalIndex` |
| D: GridTools/gt4py#2912 | `connectivities-as-types-8-typed-positions` | `refactor[next]`: `MultiIndex[D, *Ls]` (exported from `gtx`; shape checked by `kind`, the owner not); iterator-embedded positions keyed by `DimensionDefinition` and matched on the full definition; `SparseAxis(definition)` replaces `SparseTag`; `connectivity_key_over` takes a dimension or a definition, no longer a tag, and matches tables by definition; ADR 0031 section "Positions in a neighborhood" |

`NeighborTableType`,
`TableTypes` and `ts.ShiftType` land in B, `table_types` in C; ADR 0030 and
ADR 0031 are in A and B respectively.

**ICON4Py migration.** `scripts/python/migrate_connectivities.py` (PR C)
rewrites `Dimension(...)` and `FieldOffset(...)` declarations, removes Cartesian
offsets and rewrites their uses (`Koff[1]` → `KDim + 1`, `as_offset(KDim, ...)`,
imports), and renames `offset_provider_type` and the other renamed names. A
neighbor offset becomes a declaration that adopts its existing local dimension
(`Local: TypeAlias = E2CDim`), so `E2CDim` etc. keep working and offsets sharing
a local dimension stay sharers; an adopting declaration is named, in the IR and
in the provider, by its own tag. What it cannot decide from the source it
reports: string, `.value` and `.tag` provider keys, which must become
`{E2C: table}`, and a local dimension shared by offsets over different domains.
`DimensionKind.LOCAL` stays, so its uses are left alone. Run without `--write`
over the whole ICON4Py tree at `89b4967` (2026-09-21), the script rewrites 10
files (`dimension.py`, 3 stencil modules, 5 modules reading `.unit_range` and a
test declaring a dimension) and classifies `KDim` as a `CartesianIndex`,
`EdgeDim`/`CellDim`/`VertexDim` as `Index`, and all 15 `*Dim` locals
including `LsqUnkDim` as `LocalIndex`, with no conflicts; the one
dimension without evidence is a test's `SomeDim`. The 14 neighbor offsets become
declarations, none of them a sharer. It reports 52 connectivity provider keys in
13 files, 2 removable Cartesian provider entries, 5 `isinstance(..., Dimension)`
sites in 2 modules and 3 `Dimension(...)` calls that are not module-level
statements; no `.tag` keys and no local dimension shared across domains.
Declaring counts is left to ICON4Py.

## Appendices

- [[shared/connectivities-as-types/connectivities-as-types_staggering|Cartesian axes, the CW-complex reading and alignment]]:
  why an axis has exactly two cell classes and `Dims[...]` is the product complex's
  bit vector; the alignment convention and its antisymmetry; why extents are
  declared; the six axis-level alternatives and the staggering follow-ups.
- [[shared/connectivities-as-types/connectivities-as-types_identity|What type identity costs the IR, pickle and codegen]]:
  the mechanics behind Identity rules 1 and 3–6 — `DimensionDefinition`,
  pickling as a definition, fingerprinting, the injective codegen mangling and the
  `Staggered[D]` tag grammar.
- [[shared/connectivities-as-types/connectivities-as-types_typing|Decisions made by running mypy and pyright]]:
  why `Local` is annotated nowhere and must be a `TypeAlias` when shared, what the
  `__add__` self-type costs, and why `Local[C]` and `V2E.Local` cannot be
  reconciled. The two probes are its attachments.
- [[shared/connectivities-as-types/connectivities-as-types_alternatives|Alternatives considered]]:
  the alternatives rejected on grounds other than the axis levels.
- [[shared/connectivities-as-types/connectivities-as-types_slides|Slides: a walk-through deck]]:
  a thirteen-slide summary of this note for the design review, readable as a page and
  renderable with `marp-cli`. It adds no facts and links the section each slide
  compresses.
- [[shared/connectivities-as-types/connectivities-as-types_research|Tag and name constraints — full catalogue]]:
  the five name spaces; the 10 cross-object identity constraints (A1–A10),
  9 name-format constraints (F1–F9) and 7 structural constraints (S1–S7),
  each with `file:line`; per-context tables for embedded, IR, gtfn and DaCe;
  the complete concept inventory (L0–L9); class-hierarchy and name-flow
  diagrams; the two executed experiments.
- [[shared/connectivities-as-types/connectivities-as-types_dependent-typing|Background: dependent typing for mesh connectivities]]:
  a primer on value-dependent types (Π and Σ types, refinements, evidence,
  local slots vs. incidences) on a small mesh, and a mapping of each concept
  onto this design — what is kept statically, what moves to the bind-time
  check, and what is given up.
- [[shared/connectivities-as-types/connectivities-as-types_conventions|Alignment with the UGRID and SGRID conventions]]:
  an audit against the two community conventions for mesh topology and grid
  staggering — why UGRID's locations are cell degrees while SGRID's are per-axis
  bit vectors, how SGRID's four `padding` values decode into single absolute
  ranges, and the enhancements that follow (a UGRID vocabulary for
  `LocationIndex`, recording the index origin of a bound table,
  deriving incidence signs from a recorded node ordering).
- [`typing_probe.py`](typing_probe.py): the mypy /
  pyright probes behind the `Local` decisions (explicit nested class works,
  also when only the local dimension differs; generated `ClassVar` form and
  `Local[C]` reconciliation do not). Last run with mypy 2.4.0 and pyright
  1.1.414.
- [`staggered_probe.py`](staggered_probe.py): the mypy / pyright probes behind
  [Cartesian axis dimensions](#cartesian-axis-dimensions) — `Staggered[Staggered[I]]`,
  `Staggered[V2E.Local]` and `Staggered[C]` are `[type-var]` errors, while
  `Staggered[I]` stays usable where `type[Index]` is required and in
  `Dims[...]`, so no annotation in the tree widens.
