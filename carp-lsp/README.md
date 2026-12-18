# metacarp lsp

a language server for carp. it gives an editor that supports the language
server protocol the compiler's diagnostics, types, completion and navigation
while you edit, without running a build.

`metacarp lsp` runs the server on stdin and stdout. build `out/metacarp` as
described in the [top-level readme](../README.md#build), then configure the
editor to start `metacarp lsp` for `.carp` files. the server reads core from
`$CARP_DIR/core`; pass `--core <dir>` to use another directory.

## which program a file belongs to

the meaning of a name in a carp file depends on the files loaded before it, so
the server cannot check a file on its own. it checks the file as part of a
program, and chooses the program by the file's location.

the repository of a file is the nearest directory at or above it that contains
`.git`. the entry file of a repository is the file that a git load of it would
read: the file named after the repository, such as `json.carp` in `json`, or
`main.carp` if there is no such file. the program is the entry file and
everything it loads. a library file that the entry file loads is therefore
checked with the definitions that were loaded before it.

a file that the entry file does not load, such as a test or an example, is
checked as the entry file of a program of its own. the same applies to a file
outside any repository, whose relative loads are resolved against its own
directory.

a file can be part of several programs, for example a library file that both
the entry file and an open test load. it is then checked in each of them, and
its diagnostics are those found in any of them, without duplicates.

for an open file the server uses the text in the editor, not the file on disk,
so an unsaved edit in one file produces diagnostics in the files that depend
on it. git dependencies are read from the cache that a build fills. the server
never fetches them, because the load form may be half typed. a load that
cannot be read is reported at the load form:

```
1:1 metacarp: load: cannot load 'git@github.com:carpentry-org/nosuchlib@0.1.0': module source not found
```

## diagnostics

reading, expansion, resolution and type inference recover from errors and
continue, so the server reports the errors of all of them at once, and one
mistake does not hide the others. take this file, `greeter.carp` in a
repository named `greeter`:

```clojure
(doc greeting "returns a greeting for `name`.")
(defn greeting [name]
  (String.append "hello, " name))

(defn twice [name]
  (let [moved name]
    (String.append &name &moved)))

(defn main []
  (IO.println &(greeting 1)))
```

the server publishes one diagnostic for it:

```
10:16 metacarp: infer: in function `main`: in call to `greeting`: cannot unify `(Ref String)` with `Int`
```

ownership is checked on functions specialized to the types they are used at.
as in a build, that is only done for a program with no other errors, so
ownership errors appear once the other errors are fixed. with `(greeting 1)`
changed to `(greeting "you")` the server publishes:

```
7:20 metacarp: ownership: in `twice`: a borrow of `name` is used after `name` is moved
```

a diagnostic is published for the file it is in, whether or not that file is
open.

## editor features

hover shows the kind of the name under the cursor, its type at that position,
and for a global its documentation. on `greeting` in `main` the result is:

````
```carp
greeting : (Fn [(Ref String)] String)
```

returns a greeting for `name`.
````

a local shows its type (`moved : String`), a type shows as `type` and a module
as `module`. a macro or a dynamic function shows its qualified name and what it
is, such as `Tools.bump : macro`. hover also works in a program with type
errors: a function keeps its inferred type while another function fails to
check.

completion lists the names that are valid at the cursor: locals in scope, the
globals and macros of the program, the members of a module after its dot, and
type names in a type. the documentation of an item is sent when the editor asks
for that item, so the list does not carry the documentation of every name.

go to definition, find references, document highlights and rename work for
locals, globals, types, modules, macros and dynamic functions, in every program
that contains the definition. each part of a qualified name is a name of its
own: in `Point.x` the cursor on `Point` is on the type, and the cursor on `x` is
on the function. the references of a global include the declaration forms that
mention it: `doc`, `sig`, `private`, `hidden` and `implements`. the references
of a type or a module include the types it is written in, the `defmodule`,
`use` and `with` forms that name it, and that part of every qualified name. a
type and the module of the same name are one name.

a function that a type declaration derives is defined where the declaration
names it. the functions of a field, such as `Point.x`, `Point.set-x` and
`Point.update-x`, are defined at the field. the constructor of a case is
defined at the case. `init`, `copy` and `str` are defined at the name of the
type.

rename changes every place a name is written if the name is defined in the
project, and is refused for a name that core or a dependency defines. the
functions of a field take their names from the field, so renaming one of them
renames the field and the others with it. `init`, `copy` and `str` cannot be
renamed.

names in macro-generated code have no position in the source, so inside a call
to a macro such as `for` or `defn-` these features cover only the names that
appear in the text of the call.

document symbols list the definitions of a file with their module-qualified
names. signature help shows the type of the function being called and the
argument the cursor is in.

## limitations

hover and navigation do not cover the parameters and locals of a macro or a
dynamic function, or the names in quoted code, such as `'Int.inc` in the body
of a macro. the server uses full document sync, so the editor sends the whole
text of a file on every change. there is no
formatting (use `carp-fmt`), no code actions and no semantic tokens. positions
are in utf-16 code units.

## tests

`scripts/check-lsp.sh` builds the compiler and runs `carp-lsp/test/lsp.py`,
which starts the server and talks to it over the protocol, with the real core.
