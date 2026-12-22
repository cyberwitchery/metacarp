# carp-ownership

`carp-ownership` is the backend-neutral ownership pass between concrete
specialization and code generation. it classifies concrete types, runs a sound
flow-sensitive borrow check, and produces the move/borrow/delete plan the
backend consumes to emit managed c.

## type classification

types are classified as unmanaged, owned, or borrowed from declared semantics,
never from source spelling: a type is owned when a `delete` is declared for it
(string, the heap `Array`, `Box`) or when one of its fields is owned, references
are borrowed, and everything else is unmanaged.
`OwnershipClassify.facts-from-module` derives the fact table from a resolved
module by matching the `delete` interface by identity, and keeps the
constructors for the fields. the classifier lives in `classify.carp`, which
specialization loads too: the array templates ask it whether an element needs a
deleter.

## borrow checking

`Ownership.prepare` runs one flow-sensitive `analyze` pass per definition body,
threading a `BorrowState` (a moved set plus per-binding `BorrowOrigin`) through
evaluation order. it rejects, as phase-tagged errors, borrows that escape their
owner (a `Local`-origin reference in tail position) and uses of a borrow whose
owner has already moved. branch joins union moves and join origins across
`if`/`match`/`while`, `set!` updates a binding's origin, and shared-lifetime
accessors propagate an argument's origin to the result. only owned locals count
as moved, so unmanaged values are copied, not moved. when the scope of a binding
ends and no borrow of it is left, the state forgets the binding, so its size
follows the depth of the scopes and not the length of the function.

a local is moved wherever it is used as a value that the receiving code keeps:
as an argument passed by value, as the value of a `let` binding or a `set!`, as
an array element, or as the value a `match` takes apart. using an owned global
in one of those places, or as the result of a function, is an error, because
the global must still hold its value afterwards; `@` copies it. the reference
accepts a `set!` from a global and a `match` on one, which leaves one value
with two owners.

## planning

`OwnershipPlan` is a side table over `SpecializedExpr`, not a rewritten copy.
its action vocabulary follows carp's existing semantics — the planner moves,
borrows, and deletes; copying is explicit carp code, never an action inserted
here. `prepare` populates `actions` with `Delete` and `Move` actions and
`requirements` with one `DeleteFunction` per distinct deleted type. those
requirements are returned to specialization, which materializes the concrete
deleters before backend lowering.

deletes are planned for unconsumed owned let-bindings and parameters,
discarded temporaries, the value a `set!` overwrites (unless the new value's
expression consumes the binding), every unconsumed by-value `match` binding —
typed from the pattern and the constructor declarations, so bindings the
branch body never mentions are still covered — and the payloads a wildcard
(`_`) pattern slot drops. each delete is keyed to the expression that consumes
it (the let, the set! site, the branch body), so the backend can tell a
set!-site delete from a scope-exit delete on the same binder. `match-ref`
branches borrow and never schedule deletes.

a delete runs after the last use of the value and of everything that can hold a
borrow of it, so a function that works on several large values one after the
other holds one at a time. `Ownership.holders-of` follows the borrows through the
later `let`s of the scope by the types of their values. the delete stays at the
end of the scope if a borrow can be somewhere else: in a place that a `set!` or
a call writes to, or in a raw pointer, which has no lifetime.

## argument order

`RefLift` runs before the borrow check. it binds each argument of a call and
each element of a literal to a temporary, unless it is a literal, a variable, a
borrow of a variable or what a variable points to. c does not say in which order
it evaluates the arguments of a call, and a macro can evaluate one more than once
or need it to be an lvalue, so without the temporaries the backends would run
arguments in different orders.

## structured borrow places

a borrow action carries an explicit `Shared` or `Unique` mode and an
`OwnershipPlace`: a root resource followed by field, index, slice, or
dereference projections. unknown indices and slice bounds are represented
explicitly and therefore overlap conservatively. `Ownership.places-overlap?`
proves separation only for different roots and known-disjoint projections. it
compares steps only while both paths count from the same offset (a slice with a
different start shifts every step after it), and only when neither place
dereferences past the path the two provably share: two references can point at
the same memory. a place must carry a `Deref` for every step through a
reference, including one from a reference-typed root.

this representation does not itself introduce new rejection behavior. the
current planner preserves its existing decisions, while reports serialize the
borrow mode and root. later loan checking can consume the structured place
without changing the ownership-plan protocol again.

## identity invariants

ownership locations are keyed by a concrete specialization context plus the
stable expression id. ids are unique within a specialization and across the root
stream, but the space is sparse — a direct global call replaces its callee
reference node, and the pass does not renumber surviving nodes. the concrete
signature is part of the context, so two specializations of the same polymorphic
definition never collide.

```bash
carp -x test/carp-ownership.carp
```
