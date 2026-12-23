# carp-module

`carp-module` recognises the forms that load a file, and can splice a supplied
graph of carp source text into one ordered `SurfaceModule`.

the compiler uses the first part. `carp-program` follows the loads of a program
itself, and asks `ModuleLoader.loaded-path` which file a `load`, `load-once` or
`load-and-use` form names. for a `load-and-use` it also calls
`ModuleLoader.load-and-use-target`, which returns the module the form uses, and
`ModuleLoader.use-node`, which builds the `use-all` form for it.
`ModuleLoader.file-load-target` returns the name of one file of a git
reference, for `(load "repo@tag" "file.carp")`.
`ModuleLoader.compiler-prelude-text` is the source of the definitions that the
compiler adds to a program that loads core.

`ModuleLoader.load` does the second part. only tests call it, to run phases on
several files without a program. it takes `ModuleSource` values and the path of
the root, and replaces each top-level load form with the forms of the file it
names. it detects cycles and includes each file once — deduplicated by the
`ModuleSource`'s canonical `file`, so two load spellings of the same file
collapse. each file's forms are bracketed with load-stack markers the expander
consumes, keeping the compile-time `current-file` stack accurate.
`ModuleLoader.load-recovering` does the same but goes on after errors, and
returns them as diagnostics.

the package intentionally does not read files, clone repositories, or manage a
cache. those are driver concerns. paths are only names here: relative-path
normalization, git checkouts and their cache are in `driver-load.carp`, whose
`resolve-load-target` finds the file for a name.

## verification

```bash
carp -x test/execute.carp
```
