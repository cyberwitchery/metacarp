# carp-ct-env

`carp-ct-env` is a generic frame-and-cell environment for compile-time
interpreters.

frames and cells have stable integer ids. closures retain a `FrameId`, child
calls allocate a frame whose parent is that defining frame, and `set!` updates
the resolved cell. extending a scope therefore does not copy captured values.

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

epoch stamps come from one process-wide counter rather than a per-store one.
stores are copied — a warm session expands transient source against a snapshot
copy — and two copies that diverge from one base would otherwise reach the
same per-store stamp while holding different bindings.

the library contains no syntax or evaluator policy. its value type is generic,
so other interpreters can reuse it.
