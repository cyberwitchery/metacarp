# carp-surface

`carp-surface` is the lossless syntax boundary for tools built around carp.
it converts the concrete, source-located forms returned by
[`carp-reader`](https://github.com/carpentry-org/carp-reader) into a small,
standalone ast with a uniform `SurfaceNode` shape:

```clojure
(load "../carp-surface/carp-surface.carp")

(match (Surface.parse "; a note\n(defn id [x] x)")
  (Result.Success module) (IO.println &(str &module))
  (Result.Error error)    (IO.errorln &(Parser.format-error &error)))
```

each `SurfaceNode` has a `SurfaceSpan`; comments, container kinds, number widths, and the
reader's normalized reader-macro forms are retained. the library has no file,
subprocess, code-generation, name-resolution, or type-checking api.

`Surface.render` renders a node back to source-level carp without its span or
implementation boxes. it is also installed as `str` for `SurfaceNode`, so an
expanded form can be inspected directly with `(str &node)`.

## why this is separate from the compiler

the reader is reusable by formatters and linters. the compiler needs a tree it
can own without coupling later phases to parser implementation details. this
package is that boundary: the compiler, the repl and the language server use
it, while each can make its own semantic decisions. the formatter and the
linter use the reader directly.

`Surface.parse` returns the reader's `ParseErr` unchanged.
`Surface.parse-input-diagnosed` returns it as a `Diagnostic`, the type in
`carp-source` for an error of the compiler or its tools. both return only the
first error. semantic errors are not invented here; the later phases report
them.

`carp-program` reads files and cells with `Surface.read-recovering`, which is
in `editing.carp`. it goes on after errors. it returns a module in which
missing and rejected expressions are `SurfaceForm.Invalid`, and a `Diagnostic`
for each piece of text that the reader could not read.

## where it sits in the compiler

`carp-surface` loads `carp-reader`, `rc` and `carp-source`, and no phase of the
compiler. `carp-program`, `carp-module`, `carp-ct-eval`, `carp-ct-infer`,
`carp-resolve` and `carp-repl` load it directly.

[development](../docs/development.md#where-things-are) lists the phases that
source goes through and the library of each, and
[compiler architecture](../docs/compiler-architecture.md) describes how they
hand work to each other.

the existing `ast` package remains useful for macro-time source rewriting, but
does not replace this package: it uses dynamic maps and quoted values rather
than a source-located, statically shaped ast.

## macro expansion

`carp-program` follows the top-level `load` forms of a file before expansion.
it puts the forms of the loaded file in the place of the `load`, and includes
each file once. `carp-module` tells it which file a form names, and a loader
that its caller passes in returns that file. neither library does filesystem,
package-cache, or network work.

`carp-expand` runs after loading and before ordinary runtime name resolution
and type inference.
it processes top-level forms in source order: a `defmacro` registers a
compile-time binding; a later macro call receives syntax objects,
`carp-ct-eval` evaluates its body to syntax, and that result is expanded
recursively. the resulting module no longer contains macro definitions or
macro calls.

`carp-ct-eval` is an interpreter/vm for the compile-time subset of carp. it is
separate from the generated program and from `carp-backend`: no target c
executable is compiled or run merely to expand a macro. macro output is
deliberately unhygienic, matching carp's default: generated identifiers can
capture, and be captured by, surrounding names. runtime resolution then
operates only on fully expanded forms; it can share basic name types with the
expander, but not the expander's environment.

## development

```bash
carp -x test/carp-surface.carp
```
