# carp-resolve

`carp-resolve` lowers expanded `SurfaceModule` syntax into `carp-ir`. it
collects top-level declarations first, assigns ids, resolves references, and
rejects unknown names with a `SurfaceSpan`. ids are unique within the process:
locals and expressions get new ones (`CoreIR.fresh-id!`), and a global keeps
the id it had in an earlier version of the program (`CoreIR.global-id`).
unsupported syntax is a phase-tagged error rather than something passed on to
later phases.

## resolved surface

literals: `Int`, `Long`, `Float`, `Double`, `Byte`, `Char`, `String`,
`Pattern`, `Bool`, and array / static-array literals.

expressions and control flow: symbol references (local, global, imported),
calls, `do`, `if`, `set!`, `while`, `break`, multi-binding `let`, `fn`,
`match`/`match-ref`, and `(the TYPE EXPR)`.

that is the whole list. `when`, `unless`, `cond`, `for`, `and`, `or`, `case`,
`fmt`/`str*` and the `-do` variants are core macros: they are gone by the time
resolution runs, and this phase never sees them. there is no sugar table
here.

top-level declarations: `defn`/`defn-`, `def`/`def-`, `defmodule` (nested and
scoped), `with`, spliced top-level `do`, `sig`, `definterface`, `register`,
`deftemplate`, `register-type`, `implements`, `use`/`use-all`,
`system-include`, and `deftype` (generating constructors and field accessors).
directives without runtime meaning here (`doc`, `private`, `hidden`,
`defmacro`, `defndynamic`, `load`, …) are accepted and ignored.

type syntax: scalar and `Unit` types, type variables, `Named` types with
arguments, `Ref`/`ref` reference types with lifetimes, and `Fn` function types.

a bare name is looked up in the order of the reference: the locals, the
enclosing module and the top level, the `use`d modules, and then the members of
all modules. if several members are left, the name becomes an overload of them
(`CoreOverload`), and inference picks one by type. at the head of a call, only
members that take as many arguments as the call has count.

```bash
carp -x test/carp-resolve.carp
```
