---
title: "Connectivities as types — what type identity costs the IR, pickle and codegen"
author: egparedes
tags: [type-system, dimensions, nominal-types, serialization, fingerprint, metaclass, tech-debt]
created: 2026-10-01
status: draft
---

> **Appendix** to [[personal/egparedes/connectivities-as-types/connectivities-as-types|Connectivities as types]].
> The mechanics behind rules 1 and 3-6 of *Identity is the qualified Python name*:
> `DimensionDefinition`, pickling as a definition, fingerprinting, the injective
> codegen mangling, and the `Staggered[D]` tag grammar.

## Rule 1 — two levels

1. **Nothing is imported from a tag.** `DimensionDefinition(module, qualname, kind,
   is_cartesian_axis, base)` is frozen, interned and pickled by value. Comparing a definition
   with a dimension class raises `TypeError`, since one side missed its conversion;
   hash-based lookups cannot be checked and are misses. `AxisLiteral` stores the definition.
   `DimensionDefinition.from_tag(tag, kind, is_cartesian_axis=...)` rebuilds one from text:
   the pretty printer prints short names plus a header with each dimension's tag, kind
   and axis flag, from which the parser rebuilds the definitions. The roundtrip backend, which
   runs on classes, declares each dimension in its generated source with
   `common.synthesize_dimension(DimensionDefinition(...))`, a class equal to the original.
   `Staggered[D]` tags use the small grammar `<owner tag>[<base tag>]`.

## Rules 3-6 — registry, fingerprints, mangling, staggering

3. **No registry.** A `copyreg` reduction on both dimension metaclasses pickles every
   dimension class, `Staggered[D]` included, as its `DimensionDefinition`; loading returns the
   loaded class with that definition (a `sys.modules` lookup, no import), else
   `synthesize_dimension(definition)`. By-value picklers such as `cloudpickle` bypass it and
   cannot rebuild a dimension.
4. **Fingerprints are the `DimensionDefinition`.** A dimension is deconstructed as its definition
   only, so a synthesized stand-in fingerprints like the class. The definition has the `kind`, which
   decides a field's layout order and the scan axis, and the axis level
   (`CartesianAxisIndex` versus `DimensionIndex`), on which index arithmetic depends —
   so a dimension redefined under the same name with another of either does *not* reuse
   cached stages or artifacts. `Staggered[D]` goes
   through its base and inherits this; its base cannot be flipped in place, since
   the class is built from its base and its tag embeds the base tag. A connectivity
   declaration is fingerprinted by its `ConnectivityRef`: qualified name, the definitions of
   its domain, codomain and local dimension, and its counts. Consequently the ADR 0023 build cache invalidates on module renames.
5. **Codegen names need injective mangling.** `codegen_name(tag)` is a prefix
   escape — `_`→`_u`, `.`→`_d`, `:`→`_c`, `[`→`_l`, `]`→`_r` — used by gtfn, DaCe, the
   roundtrip backend and the nanobind bindings. There is no inverse: DaCe gets the
   provider keys of its connectivities passed in. The simpler
   "escape `__`, then replace `.`" is **not** injective (`".."` and `"_"`
   collide); the prefix escape is tested exhaustively over its alphabet up
   to length 4.
6. **Staggering is part of the dimension change.** The `_Staggered` name
   prefix needs a name→class lookup that qualified-name identity removes, so
   `Staggered[D]` is a real class and part of ADR 0030 (PR A), together with
   the [[personal/egparedes/connectivities-as-types/connectivities-as-types#cartesian-axis-dimensions|Cartesian axis dimensions]] its parameter is bounded on; see
   [[personal/egparedes/connectivities-as-types/connectivities-as-types#staggeredd|`Staggered[D]`]].

## The `Staggered[D]` tag

- **IR and serialization.** The tag is
  `gt4py.next.common.dimensions:Staggered[<base tag>]` — the one tag that is not a
  qualified name. `DimensionDefinition.from_tag` parses the `<owner>[<base>]` grammar
  without importing the base, the IR pretty-parser accepts it, and `codegen_name`
  escapes the brackets. Pickling goes through the definition, whose `base` rebuilds the
  partner on load; fingerprints are likewise taken through the base.
