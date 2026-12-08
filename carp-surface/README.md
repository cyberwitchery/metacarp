# carp-surface

`carp-surface` is the lossless syntax boundary for tools built around carp.
it converts the concrete, source-located forms returned by
[`carp-reader`](https://github.com/carpentry-org/carp-reader) into a small,
standalone ast with a uniform `SurfaceNode` shape:

```clojure
(load "git@github.com:carpentry-org/carp-surface@0.1.0")

(match (Surface.parse "; a note\n(defn id [x] x)")
  (Result.Success module) module
  (Result.Error error)    (panic (Parser.format-error &error)))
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
package is that boundary: the formatter, linter, language server, and compiler
can all use it, while each can make its own semantic decisions.

`Surface.parse` returns the reader's `ParseErr` unchanged. semantic errors are
not invented here; a later validation library will define compiler diagnostics.

## intended compiler package graph

```
parsec + strbuf
       │
  carp-reader
       │
  carp-surface ── carp-module ── carp-expand ── carp-resolve ── carp-infer ── carp-specialize ── carp-c
       │                 │               │               │
  formatter/linter   source graph  carp-ct-eval   carp-names      carp-types
                                                               │
                                                        carp-compiler (CLI/driver)
```

the bottom row contains reusable libraries. `carp-compiler` will only load
files, select options, compose phases, write generated c, and invoke a c
compiler. it must not become the home for asts, type algorithms, or c lowering.

the existing `ast` package remains useful for macro-time source rewriting, but
does not replace this package: it uses dynamic maps and quoted values rather
than a source-located, statically shaped ast.

## macro expansion

`carp-module` runs after reading and before expansion. it resolves a supplied
source graph and flattens top-level load directives into deterministic source
order without performing filesystem, package-cache, or network work.

`carp-expand` runs after loading and before ordinary runtime name resolution
and type inference.
it processes top-level forms in source order: a `defmacro` registers a
compile-time binding; a later macro call receives syntax objects,
`carp-ct-eval` evaluates its body to syntax, and that result is expanded
recursively. the resulting module no longer contains macro definitions or
macro calls.

`carp-ct-eval` is an interpreter/vm for the compile-time subset of carp. it is
separate from the generated program and from `carp-c`: no target c executable
is compiled or run merely to expand a macro. macro output is deliberately
unhygienic, matching carp's default: generated identifiers can capture, and be
captured by, surrounding names. runtime resolution then operates only on fully
expanded forms; it can share basic name types with the expander, but not the
expander's environment.

## development

```bash
carp -x test/carp-surface.carp
```
