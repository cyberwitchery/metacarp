# carp-ct-env

`carp-ct-env` is a generic frame-and-cell environment for compile-time
interpreters.

frames and cells have ids that no other frame or cell of the process has, and
that say nothing else: they are not positions and have no order. closures
retain a `FrameId`, child calls allocate a frame whose parent is that defining
frame, and `set!` updates the resolved cell. extending a scope therefore does
not copy captured values.

a store is a value. its frames and cells are shared through `Rc`, so a copy
costs one pointer per frame and cell, and a change to either store never shows
in the other: a frame that both share is copied the first time one of them
changes it, and a write gives the cell a new value instead of changing the old
one. a compiler can therefore keep the environment as it was after any part of
a program, and go on from there, without copying values.

calls leave frames and cells behind: the frame of each call and of each `let`,
and a cell for each parameter and local. `collect!` drops what was made since
the last `collect!` and cannot be reached any more, so a store holds what the
program defined rather than everything it ran. what stays is what the frames
the caller holds, and the frames and cells made before, refer to: through
parents, imports, bindings, and the frames that values hold, which the caller
tells it with a function. it costs work in proportion to what was made since
the last `collect!`. call it only when no call is running, because the frames
of a running call are not referred to by anything kept.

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

epoch stamps and ids come from counters that every store shares and that are
never reset. two copies that diverge from one store would otherwise reach the
same stamp while holding different bindings, or give the same id to different
frames.

the library contains no syntax or evaluator policy. its value type is generic,
so other interpreters can reuse it.
