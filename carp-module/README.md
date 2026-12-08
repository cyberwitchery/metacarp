# carp-module

`carp-module` resolves a supplied graph of carp source text into one ordered
`SurfaceModule`. it replaces top-level `(load "path")` and `(load-once "path")`
forms with their transitive source forms, detects cycles, and includes each
file once — deduplicated by the `ModuleSource`'s canonical `file`, so two load
spellings of the same file collapse. each file's forms are bracketed with
load-stack markers the expander consumes, keeping the compile-time
`current-file` stack accurate. macro expansion can therefore run over a
deterministic source stream.

the package intentionally does not read files, clone repositories, or manage a
cache. those are driver concerns. a cli, language server, test fixture, or
package resolver supplies `ModuleSource` values, then calls `ModuleLoader.load`.
paths are registry keys at this stage; relative-path normalization, git/package
resolution, and filesystem caching belong in the driver-side source provider.

## verification

```bash
carp -x test/execute.carp
```
