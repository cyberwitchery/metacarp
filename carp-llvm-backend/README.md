# carp-llvm-backend

**status: reference-suite parity.** an alternative backend that lowers a `BackendModule` (the
same lowered form `CBackend` renders to c) to llvm ir through the
[carpentry-org/llvm](https://github.com/carpentry-org/llvm) bindings. it
consumes the pipeline after `BackendLower`; everything upstream —
specialization, ownership planning, lambda lifting — is shared with the c
backend unchanged.

scope covers every example tier plus owned strings, arrays, closures, and
generic sum-type instances, with ownership-planned deletes: concrete
functions over `Int`, `Bool`, `Long`, `Double`, `Float`, `Char`, `Byte`, the fixed-width
registered types, and `Unit`; array literals and the allocate/aset-uninitialized!
builtins; lambdas (non-capturing wrapped over their lifted function, capturing
constructed over a heap environment with generated env delete/copy) and calls
through `Lambda` values (env-first when an environment is present, the c
backend's convention); string and pattern literals (borrowed static storage); `if`, `let`,
`do`, `set!`, `while`, and `break`; direct global calls; `def` globals with
runtime initializers, global reads (`Reference`/`GlobalValue`, including the
`NULL` builtin), and global `set!`; concrete sum types with constructors and
by-value `match` (nested patterns included; a match on a type that is not a
named type arrives as a `let`, see `carp-specialize`); registered intrinsics
(declared in the module, resolved by the jit from the process symbol table or by
the linker); and `deftemplate` c sources through the shim below. top-level
expressions collect into one synthesized function (`LLVMBackend.roots-symbol`)
which first calls the synthesized global-initializer function
(`LLVMBackend.init-symbol`, this backend's `carp_init_globals`; jit clients
calling individual functions must call it once themselves). every construct
beyond this records an emission error naming itself — `emit-module` returns them
joined — rather than mis-lowering.

lowering decisions worth knowing:

- `Bool` lowers to i8 to match the c backend's `bool`; conditions compare
  against zero at branch sites.
- sum types mirror the c backend's layout under the module's target data
  layout (`emit-module` takes an `LLVMTargetData`): `{ union-rep, i32 tag }`,
  where union-rep stores every payload byte with the union's size and alignment.
  a typed carrier would discard bytes that fall in its padding when another
  variant uses them. a nullary variant is `{ i8 }` like the c backend's
  `unsigned char unused`. variant access goes through memory — opaque-pointer
  typed geps overlay the active variant on the union area — so constructors
  spill to an alloca and matches store the scrutinee into a pre-allocated
  entry-block spill slot. match compiles to tag tests with the c backend's
  `abort()` on fall-through. the test asserts size and tag-offset parity
  against the host c compiler's `sizeof`/`offsetof` (`LLVMBackend.sum-layout`).
- foreign values use size, alignment, and declared field offsets queried from
  the target clang and the actual c headers. the query emits constants to ir
  without executing target code. registered type declarations survive lowering
  so emission and inspection use the same facts. the cli prepares these facts
  before emitting; embedding hosts pass what `ForeignLayouts.query` returns to
  `emit-module-with-layouts` or `emit-module-incremental-with-layouts`. missing
  value layouts are errors; incomplete types can still be used behind pointers
  and references.
- the same query asks clang for the c type of each registered function, because
  a `register` form can differ from the prototype. a c compiler that has seen the
  prototype converts the arguments and the result, for example an `Int` that is
  passed to a `long`, but llvm code passes what it is given. the form also does
  not say that a function is variadic, and a variadic call can pass its arguments
  elsewhere: arm64 macos puts them on the stack, and c promotes a float to a
  double. so a function that is variadic or has other types gets a c function
  with the registered types in the shim, `<symbol>_carpfixed_<signature>`, for
  each signature it is used at, and calls and function values use that
  (`llvm-converted?`). types are compared as clang lowers them, so signs matter
  only for types smaller than an `int`, and a pointer and an integer of its size
  are the same. other scalar functions that have a symbol are called directly,
  and so is a name that the headers do not declare. the query also asks the
  preprocessor for the names of all macros, once for each set of headers. it does
  not ask about each name, because it also records functions that no cell has
  registered yet, and these can have a macro of the same name.
- the query also finds registered functions that no symbol stands for, which only
  c code that includes the headers can call: `static` functions, `inline`
  functions without an external definition, and variables that point to a
  function. calls go through the `_carpfixed_` function too (`llvm-through-c?`). a
  function value is read through `<symbol>_carpmacrovalue`, as for a macro, so c
  gets the pointer it would get from the c backend, unless the function has to be
  converted. the probe is compiled with the program's own c flags. so it shows an
  `inline` definition only if the shim can inline it, and otherwise the function
  needs a symbol somewhere, as with the c backend.
- each c support module of a jit session includes the headers, and has its own
  copy of what is `static` in them. a wrapper is compiled once, so all calls of
  one static function share its state, but two functions that are first used in
  different cells do not share a static variable. a variable that is not `static`
  is shared.
- a c caller extends an argument that is smaller than an `int`, and clang relies
  on it when it optimizes a function. so calls from llvm code carry the same
  `zeroext` and `signext` attributes (`llvm-extend-arguments!`).
- a jit owns its layout cache within a publication generation. the key includes
  the query source, target, core directory, and c flags. for functions the
  headers take the place of the query source, and what is known about one stays
  while they are the same. resetting code also clears layout facts; native
  header changes require that same reset as cached c support. published
  inspection environments retain their own layout facts.
- aggregates cross the llvm/c call boundary through generated pointer-only
  wrappers: a c-native callee (template or header-backed registered function)
  whose signature moves an aggregate by value gets a wrapper in the shim —
  every parameter arrives by pointer, results leave through an out-pointer — so
  the c compiler performs all aggregate abi coercions on its side. the llvm side
  spills arguments to entry-block slots and calls the wrapper. llvm-to-llvm calls
  pass aggregates directly.
- the wrapper of a template is `<symbol>_carpabi`. a c function can be registered
  under several names, also with different signatures, so its wrappers are
  `<symbol>_carpabi_<signature>`. names with the same signature share one, and a
  later cell of a session uses the one that an earlier cell published.
- a name bound with `register` can be a c macro, and a macro has no symbol. most
  macros are in system headers, so only the preprocessor knows them. a call to a
  macro goes through a wrapper in the shim, `<symbol>_carpmacro_<signature>`,
  that uses the pointer protocol above. the macro gets an lvalue as its argument,
  and a macro that looks at the type of its argument, like `isnan`, can be
  registered with several signatures. a macro used as a function value is read
  through `<symbol>_carpmacrovalue`, which returns what the c backend stores,
  `(void*)<symbol>`. a name that is both a function and a macro is called as the
  macro, as in c, and its value is the function, or its `_carpfixed_` function
  if it has to be converted.
- a registered value that is not a function is read through a getter in the shim,
  because its c text can be any expression, such as `-1` or `(1 + 2)`, and has no
  symbol then. the getter is called `<name>_carpvalue`, and `<name>` is the
  `CAbi.mangle` of the text and the type. so two texts never share a getter, and
  neither does one text that is registered at two types. an aggregate leaves
  through an out-pointer. a value of type `()` is not read at all.
- a registered function or macro takes a function as a plain c function pointer,
  so its wrapper passes on the `callback` of the `Lambda`. the wrapper of a
  template passes the whole `Lambda`. the callback of a function that moves an
  aggregate is its adapter in the shim, which has the c calling convention.
- ownership-planned code works: plan-inserted deletes arrive as ordinary
  calls (declared on demand from their own call signature — the c backend
  leans on header declarations there), the `ref`/`deref` builtins (ids 5/6)
  lower to address-of (with pre-scanned slots for addressable locals) and
  loads, and the `__carp_array_free` sentinel lowers to `free` of the backing
  data. array literals malloc their data and build `{ len, capacity, data }`;
  `Array.unsafe-nth` and `Array.length` lower inline. the plan has no call for
  the value that `StaticArray.aset!` or `field-set!` overwrites, so the emitter
  deletes it at the write (`llvm-delete-in-place!`), after the new value is
  evaluated.
- `()` and a reference to it have no storage (`CAbi.storage-free?`), as in the c
  backend. parameters, arguments, results, members and closure environments leave
  them out, and `ref` and `deref` between the two run their operand and yield
  nothing. a reference to a reference to `()` is a pointer in both. `ref` makes
  it a null pointer, because reading through it loads nothing.
- `set!`-targeted binders get entry-block alloca slots (found by a pre-scan),
  so mem2reg can promote them; every other binder stays ssa. global reads and
  writes go through the mangled global (`CAbi.mangle` + `CAbi.identifier`,
  exactly the c backend's derivation), declared as zero-initialized llvm
  globals and filled by the init function in declaration order.
- a string literal mirrors the c backend's `({ static String v = "..."; &v; })`:
  a private global pointer variable initialized with the interned literal
  data, yielding a `String*` borrow of static storage. owned strings cross the
  generated c shim for copy, delete, and other runtime operations, with their
  lifetimes governed by the shared ownership plan.
- the helpers live at top level like the c backend's renderers: mutual
  recursion between defns inside a `defmodule` loses definitions during
  emission under the reference compiler. an ignored recursive call also needs
  its result type pinned (`(ignore (the LLVMValue (llvm-emit-expr ...)))`).

the entry point is `LLVMBackend.emit-module`, which fills a caller-provided
llvm context/builder/module; verification, jit execution, and object emission
stay with the caller through the bindings. `LLVMBackend.shim-translation-unit`
renders the c-native declarations (deftemplate sources, primitive templates)
into an entry-point-free c translation unit via the c backend's own renderer;
the test compiles it with clang into a dylib and `dlopen`s it with
`RTLD_GLOBAL`, so mcjit resolves the template symbols — an aot build would
link the shim object instead. since both backends read the same lowered
`BackendModule`, the mangled symbols agree by construction. a `BackendModule`
also carries its backend-neutral `BackendLineMap`; when populated, the llvm
emitter builds compile units, subprograms, file-specific lexical scopes, and
instruction locations from expression identities.

the backend also powers a session jit (`carp-session-jit.carp`): a
notebook/editor host loads it beside carp-session and gets
`SessionJit.run-cell` — the transactional cell pipeline stops at the lowered
`BackendModule` (`Session.lower-cell-plain`), which is emitted as an incremental
module into one persistent orc lljit and thread-safe llvm context. definitions,
closures, globals, and their storage stay published across cells; later modules
declare rather than redefine those symbols and carry uniquely named roots and
global-init functions. per-cell resource trackers roll back a module if roots
lookup fails. a committed definition edit conservatively clears published
native code while retaining the lljit, context, target state, and template
shim. the semantic session likewise retains one merged core/inference view;
each transient cell appends and retracts only its own ir and inference traces.
concrete specializations are cached across successful cells, so a later cell
materializes and lowers only newly reached definitions. template
specializations live in one shim dylib compiled on the first cell and reused
until a cell introduces a new specialization; a warm cell pays no clang at
all, unless it is the first to use a c function that core's headers do not
define. `run-cell` returns the cell's last integer-typed top-level value;
`run-cell-echoed` prints the result the way a driver-built binary would.
measured on an apple arm64 host against the real core: first cell 1.07 s
(includes the one shim clang), warm cells 62.8 ms, and the emit-c → clang → run
path 382.0 ms per cell (`test/jit-benchmark.carp`). before the resident semantic
view and specialization cache, the same persistent-orc path took 99.5 ms per
warm cell.

```bash
carp -x test/carp-llvm-backend.carp
CARP_DIR=<carp checkout> carp -x test/carp-session-jit.carp
```

the backend also has a driver, `metacarp --emit llvm` (`driver-llvm.carp`,
built into `out/metacarp` from `main.carp`), which shares the c driver's
whole front half (`driver-load.carp`) and prints llvm ir by default, or builds
and runs a native executable under `-b`/`-x` (object file through the llvm
target machine, linked by clang against the c shim plus a generated `main`).
`-g`/`--debug` preserves the loader's source texts and provenance, attaches
dwarf line and byte-column locations to llvm ir, and emits a `.dSYM` beside a
darwin `-b` executable before its temporary object is removed. elf targets
retain the object dwarf in the linked executable.
every runnable example — `hello.carp`, `nominal.carp`, `nested-pattern.carp`,
`signature-nominal.carp`, `polymorphic-nominal.carp`, and `squares.carp` (the
full standard library: lambdas, `copy-map`, string formatting) — runs end to
end and prints what the c driver's build prints. a carp `(defn main ...)`
becomes the executable's entry through the shim (roots first, then main, like
the c backend). `simple.carp` fails at link on its deliberately undefined
`int_inc` in both drivers alike.

the driver passes the reference test suite at parity with the c driver:
`CARP_COMPILER=$PWD/out/metacarp CARP_COMPILER_FLAGS="--emit llvm" scripts/run-carp-suite-self.sh`
reports the same score as the c driver: all 165 entries pass, with no gaps.
the driver is also self-hosting: gen-1 metacarp builds `main.carp` (compile-time
`system-include`/`add-cflag` from `LLVM.setup` flow through expansion into
the resolver and the clang command), and the self-built driver reproduces
the same suite score.

the test lowers `examples/simple.carp`, `examples/hello.carp`,
`examples/nominal.carp`, and two inline programs end to end, verifies every
module, jit-executes functions covering every supported construct (template
calls cross into the compiled shim), asserts sum-layout parity against the
host c compiler, and checks the same `BackendModule` still renders through
the c backend. requires `CARP_DIR` for the shim's `-I` include. note the
front half only specializes what is reachable from top-level expressions, so
a function must be called from a root to exist in the module. requires llvm
with a linkable `libLLVM` (homebrew keg by default, see `LLVM.setup`). on
linux the test binary needs its symbols exported (`-rdynamic`) for the jit to
resolve the support primitives; macos exports them by default.
