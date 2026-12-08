# carp-session

warm, transport-independent compiler sessions for notebook and editor hosts.

the api provides `Session.api-version`, `Session.create`,
`Session.create-from-module`, `Session.reset`, and transactional
`Session.infer-cell`. runtime definitions, macros, nominal types, interfaces,
and implementations can be committed and queried with `Session.upsert`,
`Session.remove`, and `Session.definitions`. warm editor queries expose
ownership plans, macro expansion, completion, and structured documentation.
`Session.emit-cell` emits a deterministic executable c translation unit without
mutating the session; `Session.lower-cell`/`Session.lower-cell-plain` stop the
same transactional pipeline at the lowered `BackendModule` for alternative
backends (the llvm session jit in `carp-llvm-backend/carp-session-jit.carp` —
carp-session itself stays free of `libLLVM`). `Session.create` loads and checks
core once; subsequent cells and definition rebuilds reuse the warm core
expansion, resolution, and inference snapshots.

committed overlays store declaration deltas. builtins and dispatch declarations
inherited for inference remain in the warm base or their owning earlier input;
explicit native declarations and overrides remain in the new delta.

`Session.prepare-input` supports hosts whose submissions can combine
committed declarations and transient runtime roots, including a single macro
that produces both. call it on a candidate session. it returns a
`PreparedSessionInput` with the original source, expanded runtime syntax,
committed definition reports, and a declaration flag. the session stores the
original input and its declaration projection policy; rebuilds re-expand that
source and discard its runtime roots before resolution. pure runtime inputs do
not enter the committed replay list.

`Session.infer-expanded-cell` and
`Session.lower-expanded-cell-with-known-namespaced` check and lower that syntax
without expanding it again. `SessionJit.compile-expanded-cell` publishes it
without running it. a host can therefore validate native publication before
installing the candidate session and invoking its roots. syntax keeps its
caller spans; result-capture scaffolding does not require printing or reparsing
user forms. native submission expansion retains runtime calls and assignments
instead of applying the compiler's load-time command evaluation policy.

the llvm host adds a second persistent layer: one orc lljit and thread-safe
llvm context per compiler session. each cell contributes an incremental module
containing only symbols not already published, so compiled globals and their
mutable storage survive later cells. `SessionJit.upsert`,
`SessionJit.upsert-input` and `SessionJit.remove` conservatively invalidate
published native code after a committed source change while retaining the
context, target state, and c template shim.

`SessionJit.compile-f32-function` is the deliberately narrow native-function
entry point used by the audio experiment. it accepts a named carp function of
type `(Fn [Float] Float)`, publishes an immutable generation, and returns its
callable address. a failed compilation leaves all earlier generations alive
and callable; the host owns the policy for atomically selecting one.

the immutable base expansion snapshot is shared with the current overlay via
`Rc`; it is copied only when expansion actually commits a user definition.
this keeps cheap reset support without duplicating the resident core state.

the committed input is the unit of text ownership: `upsert-input` and
`remove-input` act on a whole input in place, and a definition that arrived
in a multi-definition input cannot be edited or removed by name — the
name-keyed calls refuse with a diagnostic pointing at the owning input.
binding follows the latest committed definition of a name: replacing an
overlay definition or shadowing a base one rebinds that name's committed
dependents to the new definition (their inputs replay after it), and the
report lists them as invalidated. `remove` drops whole inputs, dependents'
inputs included, and reports every definition that disappeared.

replacement is atomic: the candidate overlay is rebuilt before it is committed,
and resolved global-reference edges identify its transitive dependents. failed
replacement leaves the previous overlay untouched. removal drops only the
named definition and that transitive closure, preserving unrelated definitions.
unchanged definitions and same-kind function, value, external, or interface
replacements retain their compatible global identities across the rebuild.
macro, type, interface, and implementation replacement/removal conservatively
invalidate every later definition until the compiler records precise semantic
use edges. a committed type exposes its generated constructors and lifecycle
functions to later cells. committed interface/implementation pairs are retained
in a deduplicated overlay dispatch table for later specialization and codegen.
syntax returned by a macro, and errors raised while evaluating its body, are
anchored to the caller's invocation span before a cell diagnostic is produced.

on an apple arm64 host, the real-core benchmark in `test/benchmark.carp`
currently creates a session in about 1.88 seconds and checks 100 43-byte cells
in about 3.80 seconds: 38.0 ms per cell, with zero failures. the measured peak
memory footprint is about 119 MB (`/usr/bin/time -l`; max rss about 234 MB).

`test/memory.carp` runs one explicit compiler warm-up, records the stabilized
allocation balance, then performs 20 cycles containing successful and failed
upserts, successful and failed cell checks, editor queries, c emission, derived
types, interface dispatch, and reset. with `--log-memory`, every measured cycle
returns exactly to that baseline; this guards against per-edit leaks while
allowing one-time lazy compiler caches to remain resident.
