# carp-backend

`carp-backend` lowers the specialized module and its ownership plan to one c
translation unit. it is two stages in one library:

`BackendLower` rewrites specialized bodies into emission shape: array literals
are hoisted out of value positions (anf-style, freed after use unless
consumed), the ownership plan's deletes are inserted at the expression that
consumes each one — let scopes, or the last use of a value and of its borrows
if `Ownership.holders-of` can follow them, `set!` sites (evaluate the new
value, delete the old, assign), by-value match branch exits, function exits for
parameters — wildcard pattern slots with a deleter are bound to fresh locals so
their payloads can be freed, capturing lambdas are lifted into closure
functions with heap-allocated environments (a captured `()` or reference to it
has no storage and is left out), and top-level results are echoed through their
`str` implementations when the driver asks.

`CBackend` renders the result: struct/sum-type layouts with unit members
elided, pattern-binding extraction, the parameterized primitive templates
(array/box copy, delete, and str loops over their element dependency), and the
final translation unit with `carp_init_globals` and `main`. c names come from
`carp-c-abi`'s mangling.

`carp_init_globals` runs every initializer that is not a c constant. they are
ordered by depth, as in the reference: a global comes after the globals and
functions that its initializer reads, sets or calls, also inside a lambda, and
so after the globals those functions use. globals of the same depth keep their
order in the program. a global whose type is `()` or a reference to it has no
storage: it is not declared, and reading it gives the unit value, but its
initializer runs like any other.

a function that is passed to a `register`ed c function is rendered as the
`callback` of its `Lambda`, a plain c function pointer. every other callee takes
the whole `Lambda`.

a `register`ed c function that is used as a value is called at its registered
type, which its prototype need not have: it can be variadic, or take a `double`
where the program says `Float`. so the unit defines a c function of the
registered type for each such use (`foreign-callers`), which calls the other one
by name and leaves the conversions to clang. clang also picks what the `Lambda`
points to. a name that has the registered type stands for itself, and so does
one that is only an address, such as `NULL` or `SIG_IGN`. clang emits no code for
a function it does not pick.

cleanup uses one body rewrite for ordinary functions and lifted callbacks,
preserving context-specific deleters and the distinction between parameter-exit
and assignment-site deletes. it resolves binding deletes once, then uses a
shared `PositionBuckets` index to select each context without rescanning the
ownership action list. resolution handles missing-deleter errors; body, root,
and closure rewriting then use the same resolved plan. negative contexts
retain the complete action order. the plan is released before backend
materialization.

cleanup retains the lifted module and closure array in their owned pair and
rewrites them through borrowed fields. each body expression is replaced in its
existing record, releasing its old tree before the next body.
signatures, parameters, capture descriptions, specialization metadata, and the
body and closure arrays retain their storage. root rewriting replaces only the
root array. public lowering entry points still borrow their inputs.

the optional `symbols.carp` pass selects native copier, deleter, and echo
symbols from a closed specialization module. it indexes implementation roles
once, preserving full reference identity, then walks concrete instances in
order. echo demands carry accepted type keys; the selected `str` signature
determines the calling convention.

expression rendering borrows its `BackendModule`, including the constructor,
copier, and deleter tables. lowering does not prime c-emission symbol state.
full translation units and standalone function sections use the same module
tables, so lowering another module cannot replace a deferred module's capture
copiers or field deleters.

c source directives also read that module's `BackendLineMap` directly, without
installing or copying it into process state. shared line, column, and file
lookups preserve independent bounds and missing-location defaults for c and
llvm. an unmapped module emits no source directives or reset marks, including
when rendered after a mapped module.

deletes name their concrete deleter symbol (resolved from the ownership
plan's requirements) — the shallow `__carp_array_free` sentinel is only a
fallback for arrays whose element type is unmanaged.

```bash
carp -x test/carp-backend.carp
```
