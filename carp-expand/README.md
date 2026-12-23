# carp-expand

`carp-expand` is the macro-expansion phase between `carp-surface` and runtime
name resolution. it processes forms in source order: `(defmacro ...)` adds a
compile-time binding, while calls to that binding run through `carp-ct-eval`
and are then recursively expanded. macro definitions are omitted from the
resulting `SurfaceModule`.

a macro's body is lowered and compiled when the macro is defined, and
`ExpandMacro` holds that code; a call runs it rather than walking the body.
forms that exist only at expansion time — an expansion to evaluate, a top-level
compile-time call — go through `CtEval.eval-node`, which compiles them the same
way.

macros are fixed-arity or rest-parameter and unhygienic, alongside top-level
and module-scoped `(defndynamic ...)` and `(defdynamic ...)` compile-time
bindings. dynamic definitions are evaluated in
source order and are omitted from the resulting `SurfaceModule`, just like
macro definitions. reopened modules share one compile-time frame, and
`(use Module)` imports that frame without copying its values.

a program expands its inputs one unit at a time with
`MacroExpand.expand-unit!`. a unit is a top-level form. a `(defmodule Name
...)` form is several units: the opening of the module, each form of its body,
and its closing, and the module stays open between them. expanding a unit
produces an `ExpandJournal`, which records the unit's reads (the names it
looked up, the cells it read, the macros, modules, metadata and settings it
used) and its changes to the compile-time environment. `MacroExpand.replay!`
applies those changes in a later expansion without expanding the unit, and
`MacroExpand.stale?` reports whether something the unit read has changed, in
which case it has to be expanded again. core's `*gensym-counter*` is handled
separately: each unit starts from the highest value the counter has had in the
process, so no name is generated twice and no unit depends on how many names
another unit generated.

prelude modules are driver policy:

```clojure
(let [config (ExpandConfig.init [@"Dynamic"])]
  (MacroExpand.expand-module-with &module &config))
```

`MacroExpand.expand-module` uses an empty prelude configuration. quasiquote,
`gensym`, and the dynamic list helpers are ordinary core code, so a module
that uses backtick macros must include `Quasiquote.carp` (and its `Dynamic`/
`List` helpers) among its sources — the driver's implicit core load does this;
standalone callers load them explicitly (see `test/execute.carp`).

the loader's load-stack markers (`Unsafe.load-stack-push!`/`-pop!`) are
consumed here: they maintain the compile-time `current-file` stack and vanish
from the expanded stream.

```clojure
(defmacro when [condition body]
  `(if %condition %body ()))
```

macro bodies may return a parameter directly, use `(quote ...)`, or use
`(quasiquote ...)` with unquote and unquote-splicing. they may also use
boolean `if`, sequential multi-binding `let`, `do`, lexical `fn` closures,
and syntax-list operations supplied by `carp-ct-eval`. variadic macros use
carp's familiar `[fixed :rest rest]` parameter form.

quoted forms remain opaque to the expander. macro output is deliberately
unhygienic, matching carp's default semantics: generated identifiers are
resolved exactly as written.

## core bootstrap gate

`test/core.carp` supplies the real `Core.carp` source registry to
`carp-module`, expands its complete transitive graph, and then expands the
source form supplied as its first program argument. the driver supplies the
three host bindings that core expects before loading: `host-arch`, `host-os`,
and `Project.get-config`. the last only makes it a compile-time function:
`carp-ct-eval` answers `Project.config` and `Project.get-config` itself, from
the project configuration it records.

core bootstrap preserves runtime declarations such as `defn`, `def`,
`implements`, and `register` while registering compile-time definitions. this
avoids requiring the compile-time evaluator to execute the entire runtime
standard library merely to make core macros available. macro calls in the
bodies of `defn` and `def` are expanded in the same pass, as in any other code.

top-level compile-time function calls are resolved through the same frame
store, evaluated for effect, and omitted from emitted runtime syntax.

a call to a `defndynamic` function inside a runtime definition (`defn`, `def`)
is evaluated at compile time and its result spliced in, as the reference does. its head resolves by
exact path only, as written or under the current module, never through a
`use` or the `Dynamic` prelude, so `(reduce ...)` under `(use Array)` stays a
runtime call.

## verification

the regular `Test` suite is checked with:

```bash
carp -b --generate-only test/carp-expand.carp
```

`test/execute.carp` is a no-framework executable integration check for nested
expansion, quotation, multi-binding `let`, rest parameters and splicing,
returned closures, computed collections, dynamic helpers, core bootstrap
macros, and arity diagnostics. it is useful when the host compiler's
`Test`/color code generation is unavailable:

```bash
carp -b --generate-only test/execute.carp
```

the complete core registry gate is:

```bash
carp -b test/core.carp
out/Untitled '(Debug.memory-logged (println "ok"))'
```

without an argument, as in `carp -x test/core.carp`, it checks what a few macros
of core expand to. it exits with a code other than 0 if a check or a phase
fails.

with an argument, it prints the expanded final form using `SurfaceNode.str`; spans and internal
ast wrappers are omitted. compile-time closures retain stable frame ids and
bindings live in shared cells, avoiding whole-environment copies at each
definition and call.
