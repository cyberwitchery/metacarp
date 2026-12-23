# carp-frontend

`carp-frontend` loads the phases from loading to type inference, and defines
what the code that runs them shares: the error type, the source map and the
module that inference produces. it loads no backend or c renderer. it does not
run the phases itself. [`carp-program`](../carp-program/README.md) does that,
for the batch compiler, sessions, the repl and the language server.

`CompileError` is an error with the phase that rejected the input, a message
and, if the phase could tell, a span. `CompileError.render` returns it as the
text that the drivers print, with the span as `file:line:column`.
`*source-map*` holds the spans of the last compilation, and
`*source-map-files*` and `*source-map-texts*` hold the files it read, which
turn a span into a line and a column.

`AnnotatedModule` pairs the derived core ir with its inference result.
`Program.annotated` assembles it from a program, and lowering starts from it.
`CarpCompiler.annotate-program` does the same for a program without
diagnostics, and also sets the source map. the batch, library and
ownership-tooling entry points of `CarpCompiler` all go through it.

`CompilerFrontend.phase-mark!` prints the name of a phase to stderr if
`CARP_DEBUG_PHASES` is set.

see [the architecture](../docs/compiler-architecture.md) for the preparation,
planning, and emission boundaries.

```sh
carp -x test/carp-frontend.carp
```
