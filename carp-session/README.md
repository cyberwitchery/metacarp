# carp-session

warm, transport-independent compiler sessions for notebook and editor hosts.

a session is a `Program` (see `carp-program`) whose inputs are its base,
usually core, followed by the inputs a host commits, in commit order.
`Session.create` reads core from a core directory once; `create-from-base` and
`create-from-module` start from other inputs. `create-from-base` also takes the
`SourceFiles` that loads read, so a host can give files texts other than what
is on disk, and the session reads every later load from them. `Session.api-version` says which
version of this api a host talks to.

committing goes through the program. `upsert-input` commits a whole input: one
committed under the same id is replaced in its place, so the inputs after it
keep reading it, and a new one comes last. `upsert` commits one definition and
`upsert-cell` one REPL declaration or metadata form, each replacing the
definition of its name. `remove-input` and `remove-inputs` drop inputs, and
`remove` drops the one-definition input that holds a name. every commit
derives the program with the change first and is refused, leaving the session
as it was, if that adds a diagnostic. `upsert` and `remove` report which other
definitions changed. `reset` drops every committed input and keeps the base.

`prepare-input` serves hosts whose submissions mix declarations and runtime
code, including a macro that produces both. it commits the declarations of an
input, read in its place or last, and returns its runtime forms with their
spans, without running them. an input whose forms only run commits nothing.
`infer-expanded-cell` and `lower-expanded-cell-with-known-namespaced` take
those forms as they are, without expanding them again.

queries do not commit. `infer-cell` types a cell against the session,
`emit-cell` compiles it to a c translation unit, and `lower-cell` and its
variants stop at the lowered `BackendModule` for other backends.
`definitions`, `inputs`, `globals`, `complete`, `doc`, `type-of`, `uses`,
`ownership`, `expand` and `trace-expand` answer questions about the committed
program. `analysis` returns the program with uncommitted inputs added, whatever
diagnostics they bring, for editing tools to ask about.

the llvm host in `carp-llvm-backend/carp-session-jit.carp` adds a native layer:
one orc lljit and llvm context per session. each cell contributes a module with
only the symbols not yet published, so compiled globals and their storage
survive later cells. `SessionJit.upsert`, `upsert-input` and `remove` commit
through the session and drop all published code. `compile-f32-function`
publishes one `(Fn [Float] Float)` function and returns its address, which
stays valid until `reset-code!` or `dispose`. carp-session itself does not link
libLLVM.

`test/memory.carp` runs one warm-up cycle, records the allocation balance, then
runs 20 cycles of successful and failed commits, cell checks, queries, c
emission, derived types, interface dispatch and reset. with `--log-memory`,
every cycle returns to that balance.
