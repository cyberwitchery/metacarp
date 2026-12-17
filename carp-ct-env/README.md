# carp-ct-env

`carp-ct-env` is a generic frame-and-cell environment for compile-time
interpreters.

frames and cells have ids that are unique in the process and carry no other
meaning: they are not positions and have no order. closures retain a `FrameId`,
child calls allocate a frame whose parent is that defining frame, and `set!`
updates the resolved cell. extending a scope therefore does not copy captured
values.

a store has value semantics. its frames and cells are shared through `Rc`, so
copying a store costs one pointer per frame and cell, and a change to one copy
is never visible in the other. a shared frame is copied the first time one of
the stores changes it (copy-on-write), and a write replaces the value of a cell
instead of mutating it. a compiler can therefore keep a snapshot of the
environment after any part of a program and continue from it later, without
copying values.

calls create frames and cells: a frame for each call and each `let`, and a cell
for each parameter and local. `collect!` is the garbage collector for them. it
frees the frames and cells that were created since the last `collect!` and are
no longer reachable, so a store keeps what the program defined and not
everything it ran. the roots are the frames the caller passes in and every
frame and cell that existed at the last `collect!`. reachability follows
parents, imports, bindings, and the frames held by values, which the caller
reports through a function. the cost is proportional to what was created since
the last `collect!`. call it only when no call is running, because the frames
of a running call are not reachable from the roots.

a frame answers by scanning its bindings until it outgrows `index-threshold`,
at which point it builds a name index and keeps it up to date. the frames
created per call and per `let` hold a handful of bindings and never build one;
a module frame holding all of core would otherwise be scanned, name by name,
by every reference that has to walk out to it.

two kinds of binding are distinguished, because callers cache resolutions:

- `define!` binds a name a free reference elsewhere can see, and advances the
  store's `epoch`.
- `define-local!` binds a parameter, a `let` value or a loop variable. a
  caller that has already classified its local names cannot have a cached
  resolution invalidated by one, so the epoch stays where it is. binding
  locals through `define!` instead would invalidate every cached resolution on
  every call.

`add-import!` also advances the epoch: an import changes what every name in
the importing frame can mean.

epoch stamps and ids come from counters that all stores share and that are
never reset. with a counter per store, two copies that diverge from one store
would reach the same stamp while holding different bindings, or give the same
id to different frames.

the library contains no syntax or evaluator policy. its value type is generic,
so other interpreters can reuse it.
