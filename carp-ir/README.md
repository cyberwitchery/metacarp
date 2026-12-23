# carp-ir

`carp-ir` defines the resolved, compiler-owned core representation shared by
resolution, inference, and specialization. `CoreRef.id` is the identity of a
binding. names remain for diagnostics and generated symbols, and to find a
definition by its name, such as `main`.

ids come from `CoreIR.fresh-id!` and are unique in the process. a global keeps
its id from one version of a program to the next, because `CoreIR.global-id`
looks it up by kind and name. expressions have ids too. resolution and
derivation build them with the id -1, and `CoreIR.identified` and
`CoreIR.identified-function` replace each -1 with a fresh id.

`CoreExpr` covers literals, resolved references, calls, `if`, `do`, lexical
`let`, `set!`, `while`, `break`, `match`, lambdas, array and static-array
literals, and explicit type annotations. `CoreExpr.Invalid` takes the place of
an expression that could not be resolved, and is never compiled.

`CoreModule` carries function definitions, values, builtins and builtin
sources, `sig` declarations, type and constructor declarations, the names of
recursive types, interface signatures, implementation registrations, overloads,
requested system includes, and top-level expressions. it has no dependency on
the reader, macro expander, or type implementation.

`CoreIR.append-module!` appends a module's complete payload in place;
`CoreIR.append-modules` copies the left module and uses the same append path.
`module-transactions.carp` adds `CoreIR.mark-module` and
`CoreIR.retract-module!`. a mark records array boundaries for append-only
rollback on the same module, including nested checkpoints. it does not restore
edits to entries that existed before the mark. these helpers cover all 13
fields, including recursive type names and overloads. only tests call them. the
compiler assembles a module from the records of a program instead, with
`Program.annotated` in [`carp-program`](../carp-program/README.md).
