# metacarp lsp

a language server for carp. it is for people who edit carp in an editor that
speaks the language server protocol and want the compiler's errors, types and
names while they type, without running a build.

`metacarp lsp` runs the server on stdin and stdout. build `out/metacarp` as the
[top-level readme](../README.md#build) describes, then tell the editor to start
`metacarp lsp` for files that end in `.carp`. the server reads core from
`$CARP_DIR/core`, and `--core <dir>` names another directory.

## what a file is checked as

a carp file is checked as part of a program, because what its names mean
depends on the files loaded before it. the server works out which program that
is from where the file lies.

the repository of a file is the nearest directory at or above it that holds a
`.git`. its program starts at the file a git load of the repository would read:
the file named after the repository, such as `json.carp` in `json`, or else
`main.carp`. every file that program loads is checked in it, so a library file
sees what the entry file loaded before it.

a file that no such program loads, such as a test or an example, is checked as
a program of its own that starts at that file. so is a file outside any
repository, with relative loads taken from its own directory.

a file can belong to several programs, for example a library file that both the
entry file and an open test load. an edit to it is checked in each, and its
diagnostics are the ones any of them finds, each once.

open files are read from the editor, not from disk, so an unsaved edit in one
file shows the errors it causes in another. a git dependency is read from the
cache a build filled and is never fetched by the server, since the text that
names it may be half typed. a load that cannot be read is reported where it is
written:

```
1:1 metacarp: load: cannot load 'git@github.com:carpentry-org/nosuchlib@0.1.0': module source not found
```

## what it reports

every phase of the compiler reports what it finds: reading, expansion,
resolution and type inference go on after an error, so one mistake does not
hide the others. take this file, `greeter.carp` in a repository named
`greeter`:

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

ownership is checked as in a build, once nothing else is wrong, because it is
checked on functions at the types they are used at. with `(greeting 1)` changed
to `(greeting "you")` the server publishes:

```
7:20 metacarp: ownership: in `twice`: a borrow of `name` is used after `name` is moved
```

diagnostics are published for the file they are in, whether or not it is open.

## what it answers

hover shows what the name under the cursor is, the type it has there, and the
documentation of a global. on `greeting` in `main` it answers:

````
```carp
greeting : (Fn [(Ref String)] String)
```

returns a greeting for `name`.
````

a local shows its type (`moved : String`), a type shows as `type` and the head
of a macro call as `macro`. types are shown beside errors too: a function
keeps its type while another one fails.

completion offers the names that can be written at the cursor: locals in scope,
the globals and macros of the program, the members of a module after its dot,
and types where a type is written.

definition, references and highlights follow a name to where it is defined and
to every place it is written, in every program that holds its definition. the
forms that say something about a global count as places it is written: `doc`,
`sig`, `private`, `hidden` and `implements`. rename edits all of those places
for a name the project defines, and refuses a name that core or a dependency
defines. a name that a macro wrote is written nowhere, so nothing is answered
or edited inside the expansion of `for` or `defn-`, only on what the text
holds.

document symbols list the definitions of a file with the modules they are in,
and signature help shows the type of the function whose call is being written
and which argument the cursor is on.

## what it does not do

types, macros and the functions a type derives, such as `Point.x` and
`Point.init`, have no definition, references or rename. completion items carry
no documentation. the server takes the whole text of a file on each change, it
does not format (that is `carp-fmt`), and it offers no code actions and no
semantic tokens. positions are counted in utf-16 code units.

## tests

`scripts/check-lsp.sh` builds the compiler and runs `carp-lsp/test/lsp.py`,
which drives the server through its protocol against real core.
