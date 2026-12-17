# carp-session

warm, transport-independent compiler sessions for notebook and editor hosts.

a session is a `Program` (see `carp-program`) whose inputs are its base,
usually core, followed by the inputs a host commits, in commit order.
`Session.create` reads core from a core directory once; `create-from-base` and
`create-from-module` start from other inputs. `create-from-base` also takes the
`SourceFiles` that loads are read from, so a host can supply texts for files
that differ from the files on disk, and the session uses them for every later
load. `Session.api-version` returns the version of this api.

a commit changes the inputs of the program. `upsert-input` commits a whole
input: if an input with the same id is already committed, the new one takes its
position, so that the inputs after it still see its definitions, and otherwise
it is appended. `upsert` commits one definition and `upsert-cell` one REPL
declaration or metadata form; each replaces the definition of the same name.
`remove-input` and `remove-inputs` remove inputs, and `remove` removes the
input that contains a given definition, if it contains no other. every commit
first derives the program with the change. if that program has a new
diagnostic, the commit is rejected and the session stays as it was. `upsert`
and `remove` report which other definitions changed. `reset` removes every
committed input and keeps the base.

`prepare-input` is for hosts whose submissions mix declarations and runtime
code, including a macro call that expands to both. it commits the declarations
of an input, at the position of the committed input with the same id or at the
end, and returns the input's runtime forms with their spans, without running
them. an input that has only runtime forms commits nothing.
`infer-expanded-cell` and `lower-expanded-cell-with-known-namespaced` take
those forms and do not expand them again.

queries do not commit. `infer-cell` types a cell against the session,
`emit-cell` compiles it to a c translation unit, and `lower-cell` and its
variants stop at the lowered `BackendModule`, for other backends.
`definitions`, `inputs`, `globals`, `complete`, `doc`, `type-of`, `uses`,
`ownership`, `expand` and `trace-expand` query the committed program.
`analysis` returns the program with uncommitted inputs added and does not fail
if they add diagnostics, so that editing tools can query a program that has
errors.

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
