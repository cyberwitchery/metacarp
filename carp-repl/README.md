# metacarp repl

a carp terminal repl over the existing compiler session and llvm jit.

runs on macos and linux. requires clang, the existing llvm bindings, a linkable
`libLLVM`, libedit (`libedit-dev` on debian and ubuntu), and carp core. build
`out/metacarp` as the [top-level readme](../README.md#build) describes, then,
from the repository root:

```sh
./out/metacarp
```

with no arguments, `metacarp` opens the repl using `$CARP_DIR/core`. use
`metacarp repl --core <dir> --no-history` for explicit options. file arguments
compile, for example `metacarp -x program.carp`.

the pinned `carp-reader@0.5.0` dependency includes `Reader.read-syntax`.
for reader development, `--package-override <reference>=<source.carp>` overrides
one exact reference; `CARP_PACKAGE_OVERRIDES` supplies newline-separated
defaults. missing sources fail instead of falling back to a cached release.

`--core <dir>` overrides `$CARP_DIR/core`. `--help` lists all commands.
piped input has no prompts or editor escape sequences.

```clojure
(defn twice [x] (Int.* 2 x))
(twice 21)
; 42, retained as _1

(Int.+ _1 1)
; 43

(String.append "hello" "!")
; "hello!", retained as _3

(String.length _3)
; 6
```

## editing

the editor is carp calling system libedit and terminal primitives through
`register`. there is no hand-written c editor or c shim.

| key | action |
| --- | --- |
| enter | submit complete input; continue incomplete input |
| ctrl-j | insert an indented newline |
| alt-enter | force submission, including malformed input |
| up / down | recall history and restore the current draft |
| left / right, home / end, ctrl-a / e | move the cursor |
| alt-b / f, ctrl-w / k / y | word movement, kill, and yank |
| ctrl-r | search history |
| ctrl-_ | undo buffer changes |
| tab | complete the whole symbol around the cursor |
| f1 | show documentation for the name at the cursor, which in a qualified name is one part of it |
| f2 | check the buffer without committing or executing |
| ctrl-c | cancel input or an edit |
| ctrl-d | exit at an empty prompt; delete at the cursor otherwise |

multiline input is one buffer and one history item. bracketed paste inserts
editable text; embedded newlines never submit it. lexical colors and matching
delimiters come from the shared reader, including incomplete input. binding
styles, local completion, and f1 types come from actual compiler resolution
and inference. function declaration names retain their role when an unfinished
body has no inferred type. macro bodies use their compile-time environment.
quoted data does not offer value completions. type-namespace queries currently report
unavailable. feedback uses at most three lines and
expires when the buffer or cursor changes. `NO_COLOR` disables colors;
`TERM=dumb` uses libedit's native presentation.

logical continuation lines show `·> ` with the same prompt margin as the first
line, including the wider history-editing prompt. prompts are display decoration;
source, cursor queries, recalled history, and export retain the original text.
the renderer updates changed rows in one output batch. unchanged rows stay in
place, including unchanged styled prefixes within an edited row. shorter rows
erase only their old tail. terminal resize invalidates the cached layout.

enter and ctrl-j derive indentation from the shared reader's recovered tree.
calls align with their first argument, body forms nest two columns from their
opener, and collections align with their first element. closing delimiters align
with their opener. unfinished strings and patterns receive a literal newline
without inserted spaces. bracketed paste preserves the supplied indentation.

while a new analysis is pending, untouched source spans retain provisional
formatting. reader replies recheck token boundaries, and current semantic
results replace that formatting even when analysis is partial or unavailable.
this presentation cache supplies no completion, documentation, or diagnostic
facts. local bindings use italics with the terminal's default foreground.

history keeps up to 1,000 unique entries, including compiler failures. its
location is `--history <file>`, `$METACARP_HISTORY`, or
`$XDG_STATE_HOME/metacarp/history`, falling back to
`$HOME/.local/state/metacarp/history`. `--no-history` or an empty
`METACARP_HISTORY` disables persistence. loading history never evaluates it.

## output

long command and result output opens a pager in an interactive terminal.
space, page down, or ctrl-f advance a page; `b`, page up, or ctrl-b go back.
arrows or `j`/`k` move one row. home/end or `g`/`G` select the first/last page.
`/` starts a literal unicode search; enter accepts it, and `n`/`N` repeat it
forward/backward. resizing reflows the same source position. `q`, escape,
ctrl-c, or ctrl-d close the pager and return to the repl.

pipes and simple terminals receive the original output without paging.

## session and results

definitions persist. compiler errors leave accepted source available. mixed
declarations and expressions are prepared before native execution: successful
submissions commit declarations and execute runtime roots once. native
preparation failure preserves the previous semantic and runtime state.

function and value revisions preserve unrelated native globals and result
handles. the compiler compares resolved bodies and abi declarations, then follows
the emitted llvm and c dependency graphs to invalidate affected specializations.
changed bindings receive fresh symbols. historical values and view handles keep
their original code; future inspection queries use current provider versions.
published versions stay resident until reset.

editing an input preserves its unchanged value initializers. submitting a new
value declaration explicitly initializes that binding again. type, interface,
foreign, and compile-time definition changes retain a conservative reset boundary.
reset releases retained values before retiring their code. the repl reports
native resets. declarations can still fail when first specialized; acceptance
does not compile every possible polymorphic instance.

the final non-unit value is retained in one of 32 live slots, with a monotonic
`_N` alias; `_` names the newest. scalars are copied into expression scope.
owned values are borrowed; use `@_N` to copy when ownership is required.
string literals are copied into owned results. other borrowed results use
a temporary bounded view without retention; their original expression is
ownership-checked before capture. at capacity, new owned results use a temporary slot, are displayed once, and
are immediately released. existing handles stay live.

`:results` lists handles. `:inspect N` displays a type and bounded value.
selectors follow checked array indices, record fields, active sum payloads,
and closure captures: `:inspect N 1 field 0`. a sum payload can be selected by
its logical field index; a closure capture by its original name. inspection
borrows stored values and never reevaluates their source. closures remain
callable, for example `(@_1 42)`. `:drop N` releases n and newer handles.

automatic display and inspection both apply limits before traversing values:
32 children, six compound levels, and 4,096 output bytes by default. use
`:inspect N --offset 100 --count 20 --depth 3 --bytes 2048` to page a view.
offsets select children for collections and utf-8 bytes for strings; a string
offset advances to a character boundary. string views scan only through the
offset and bounded slice. maximum options are offset 1,048,576, count 1,024,
depth 32, and bytes 65,536. a truncation marker can extend the byte limit.

custom views use the same `defview` mechanism as gt4carp:

```carp
(deftype Point [x Int y Int])

(defview show-point [point Point]
  (=> (View.text)
      (View.title @"Coordinates")
      (View.content (fmt "point(%d, %d)" @(Point.x point) @(Point.y point)))))
```

`:inspect N --views` lists applicable selectors. `:inspect N --view show-point`
selects one. `--raw` or `--view gtRawFor` uses the compiler's native structural
view. custom views use their declared priorities; the terminal's `Raw` view has
priority 90. text, listing, and columned views render as terminal text. bitmap
views report their dimensions. native field and index selectors still navigate
borrowed storage.

the [shared view runtime](../carp-views/README.md) supplies declarations, bounded
requests, item providers, and object ownership. source-aware callbacks receive
`ViewRequest` bounds without copying the source collection. the repl invokes
providers through ordinary interface dispatch and caches typed queries for the
current native generation. custom callbacks remain native user code and must
bound their own work and allocations. this api belongs to the warm base and
survives reset.

`:browse N [selectors]` opens a structured viewer over a retained result.
up/down or j/k move through rows, space/page down and b/page up change pages,
and home/end jump within counted collections. enter or right opens the selected
item; left, backspace, or h returns to the parent with its prior selection and
page. tab cycles declared views. `[` and `]` scroll wide tables horizontally.
q, escape, ctrl-c, and ctrl-d close the viewer. pipes and simple terminals
receive a bounded plain snapshot.

text views scroll and request further utf-8 byte windows at their boundaries.
trees retain the displayed child leases until their window changes or the
handle closes. bitmap views sample rgba pixels to the viewport and byte budget;
color terminals display blocks, and `NO_COLOR` selects a monochrome rendering.
partial alpha is composited over black. native `Raw` views use recorded fields,
active sum payloads, sequence elements, and closure captures.

the viewer receives owned pages and opaque generation-checked handles through
`ReplViewClient`. native pointers and callbacks stay inside the engine. closing
a parent does not invalidate a selected child; dropping its source result or
retiring the runtime invalidates both. provider windows are bounded before
rendering, and an idle viewer does not repaint or invoke providers.

a macro can emit declarations and runtime expressions in one top-level
sequence. the compiler prepares one expanded syntax tree, commits its declaration
projection, then executes its runtime roots once. type, ownership, or native
publication errors leave the previous session intact. rebuilding accepted
source restores declarations without executing its runtime roots. history and
export retain the original invocation.

```clojure
(defmacro define-and-call [name value]
  `(do (defn %name [] %value) (%name)))

(define-and-call answer 42)
; 42, retained as _1
(answer)
; 42
```

f2 checks the same prepared syntax without committing or executing it. loading
an exported source sequence in the repl explicitly executes its runtime parts.

## queries and editable source

`:type`, `:doc`, `:complete`, `:expand`, `:expand-1`, and `:ownership`
query the warm compiler session. ownership reports include action kinds and
source byte ranges.

`:llvm` inspects retained native publications:

| command | view |
| --- | --- |
| `:llvm` | the last evaluated cell's emitted roots |
| `:llvm name` | published instances of a committed runtime definition |
| `:llvm --deps [name]` | referenced llvm values and associated initializers |
| `:llvm --full [name]` | complete modules containing the selected artifacts |

each view identifies its publication, jit generation, and source revision.
globals show their storage and initializer; functions show the concrete
instances actually published. an unmaterialized definition reports “not
compiled yet.” auxiliary inspection helpers and failed inputs do not replace
the last evaluated cell. retiring native code also retires its artifacts.

ir is copied from emission before orc optimization. default views are focused
excerpts; complete modules include types, metadata, core, and other support.
native templates appear as llvm declarations because their implementation is
compiled by the existing c backend. inspection reads stored artifacts and
preserves native values; initializer code describes source initialization.

`:c` inspects retained c support artifacts using the same published binding
identities and last evaluated cell:

| command | view |
| --- | --- |
| `:c` | generated c support reachable from the last evaluated cell |
| `:c name` | generated c support reachable from a published binding |
| `:c --full [name]` | exact translation units containing that support |
| `:c-render <source>` | explicit alternate compilation through the c backend |

cells run through llvm. generated c support consists of native templates,
abi adapters, allocation helpers, and indirect-call helpers. a selection with
no generated c support reports that state; it does not manufacture c for the
cell. header-provided implementations have no retained generated body.
dependency selection follows emitted llvm operands and declared template and
adapter edges. it is a static dependency view, not an execution trace. raw c
template bodies and included headers are not parsed to infer further edges.
focused fragments are excerpts; use `--full` for their includes and declarations.

c fragments and complete units are captured during rendering. clang from the
linked llvm installation compiles support to ir; that module and the cell's
llvm module are published under one orc resource tracker. the jit commits
artifacts and materialization caches only after publication and lookup succeed.
a failed publication removes both modules. inspection neither recompiles nor
reads scratch files.

c support belongs to its jit session and native generation. abi boundary changes
and reset retire c code, llvm code, caches, and artifacts together. a discarded
staged session cannot leave native definitions in another session. the next
successful call compiles the active template definition. included runtime
implementations use explicit compiler annotations to import existing host or
session definitions, preserving shared runtime state.


`:c-render` labels its output as an alternate c-backend rendering that the
repl did not execute. it restores transient compiler settings on success and
failure, preserves published artifacts and live values, and does not commit
the supplied source.

`:history` is the current process's source journal, distinct from persisted
editor recall. it includes failed inputs and dependency status. `:edit N`
seeds an editable buffer and replaces the owning input only after successful
submission. inputs containing several declarations are edited together.
`:replay N` explicitly reevaluates source. no edit or removal automatically
replays expression effects.

resolved references determine transitive dependencies. native generation
changes conservatively mark earlier entries stale. `:remove N` previews the
affected inputs; `:remove! N` applies that preview only at the same journal
revision. failed edits cannot become active removal targets.

`:export <file>` writes active declarations in session replay order.
`:export-transcript <file>` writes submitted source revisions, including failed
attempts, with status comments. exported active source excludes past runtime
effects and displayed results.

## boundaries and validation

the terminal knows buffer text, cursor positions, and structured query replies.
it has no compiler or jit state. `protocol.carp` defines the language interface;
`worker-protocol.carp` carries owned commands, language replies, view pages,
and source checkpoints across a process boundary. codecs come from the same
record and sum declarations. the native view prelude uses their plain type
declarations, without the host's transport or callbacks.

`remote.carp` supervises a fresh executable started with `posix_spawn`.
the execution process owns the engine, compiler service thread, jit, native
values, and view callbacks. private pipes carry framed messages; a separate
pty carries native stdin and terminal output; separately redirected stderr is
preserved. a stable wake descriptor covers
protocol replies, pty output, and worker exit across process replacement.
`service.carp` serializes compiler access inside that process; `language.carp` adapts
the shared reader and the session's analysis of the buffer (`Session.analysis`,
`ProgramQuery`). `display.carp` renders supplied
ranges and pairs. it does not recognize language syntax. `engine.carp` adapts
`Session` and `SessionJit`; `values.carp` owns typed result channels;
`journal.carp` tracks source history.

reader facts arrive before semantic analysis. cursor queries reuse the current
analysis. every reply carries document, source, and session revisions; editing
replies also carry a request id and cursor. superseded replies are discarded.
the execution process pauses and drains the service before accessing its engine.
the service thread inherits blocked terminal signals when it is created. while editing
or paging, the terminal loop consumes those signals synchronously. it updates
the layout on resize and restores terminal mode before delegating termination
or suspension to the original signal disposition. libedit's asynchronous signal
handlers are disabled because their rearming depends on its builtin reader.
the caller's signal mask is restored when input finishes.

semantic previews have a two-million-unit work budget and a 500 ms deadline.
f1 documentation and an f2 check have the same budget and a 5 s deadline,
since they are asked for and ctrl-c cancels them.
they restore compile-time state and never commit source or publish native code.
the vm checks the budget at every instruction. automatic previews and f1
refuse compile-time file reads; f2 explicitly permits them within the same
bounds.
buffers over 256 KiB report analysis unavailable. incomplete and failed
analysis retain reader facts and available scope facts; unknown types stay
unknown. quiet diagnostics appear after 450 ms.

ctrl-c cancels editing. during execution or a native inspection callback, it
terminates the worker's process group and returns to the editor. a crash or
unexpected worker exit uses the same recovery path. the worker writes no core
dump (its soft core limit is 0), so a crash returns at once instead of waiting
for a core of the whole compiler to be written. native values and view
handles are discarded; accepted source and the journal stay in the parent.
`:history`, `:defs`, and export remain available while execution is stopped.

use `:reinit` to discard native state and rebuild accepted declarations in a
fresh worker. it also works while execution is healthy: the current worker
releases its retained values and stops before its replacement starts. source
and history remain; live results and mutations are discarded. reinitialization
discards the runtime roots of mixed submissions and never replays past expression
effects. global initializers run again when the rebuilt native state is first
used. source checkpoints are acknowledged before native execution or cleanup
callbacks begin, including after a mixed macro has committed declarations.
each worker has its own scratch directory. cleanup removes compiler artifacts
without following symlinks or removing unknown files. a parent lifeline stops
the worker's execution group if the terminal process exits unexpectedly.

runtime i/o already performed cannot be undone. type completion and docs use a
separate compiler-owned type namespace, including pending declarations,
parameters, and declaration generations. automatic analysis retains its
cooperative limits; cancellation of a blocked native preview can terminate the
execution worker after its cancellation grace period.

run the input, reader-to-editor, display, service, process, and real pty tests:

```sh
scripts/check-repl.sh
```

input and reader-to-editor tests also run in the compiler phase suite.
native display, browser, and service checks run with the repl check, on macos and
linux.
the shared view runtime and engine handle checks also run in llvm assurance.
session, jit, c backend, and llvm backend tests cover the underlying contracts.

## platforms

`if-linux` in `native.carp` picks each platform's primitives when the repl is
compiled, and only the chosen one is emitted:

| | macos | linux |
|---|---|---|
| wakeups | kqueue, `EVFILT_PROC` for worker exit | epoll, a pidfd for worker exit |
| worker descriptors | `POSIX_SPAWN_CLOEXEC_DEFAULT` | `posix_spawn_file_actions_addclosefrom_np` |
| executable, environment | `_NSGetExecutablePath`, `_NSGetEnviron` | `/proc/self/exe`, `environ` |
| sigpipe on private writers | `F_SETNOSIGPIPE` per descriptor | ignored in the frontend, reset in the worker |
| errno | `__error` | `__errno_location` |

the worker's channels are descriptors 3 to 6 on both. text width is measured
under a `C.UTF-8` locale where one exists, because glibc's `wcwidth` measures
nothing beyond ascii in the `C` locale a program starts in.
