# metacarp

metacarp is a compiler for [carp](https://github.com/carp-lang/Carp), written
in carp. it reads carp source and emits c or llvm ir, builds and runs
executables, and has a terminal repl.

it compiles itself: the compiler it builds from its own source emits the same
c for that source as the compiler that built it. the test suite of the
reference compiler passes when run through it. it is not a drop-in replacement
for the reference, and the [differences](#differences-from-the-reference) are
listed below.

## build

you need the reference carp compiler, `clang`, llvm 21 or later with its
development headers and a linkable `libLLVM`, and libedit (part of macos,
`libedit-dev` on debian and ubuntu). the repl also needs the `clang` that
belongs to that llvm. `CARP_DIR` has to point at a checkout of the reference
carp repository, because its `core/` is the standard library.

a fresh checkout builds in two steps. the reference cannot build the llvm
backend, so it builds `bootstrap.carp`, which is the compiler with the c
backend only, and that builds metacarp:

```sh
carp -b --optimize bootstrap.carp
./out/metacarp-bootstrap -c "$CARP_DIR/core" --optimize -b -o out/metacarp main.carp
```

this gives you `out/metacarp`. from then on metacarp rebuilds itself from the
current source:

```sh
./scripts/run-assurance.sh bootstrap
```

## usage

to compile a program and run it:

```sh
./out/metacarp -x examples/squares.carp
# sum of squares of the even numbers in 1..10 = 220
```

`-b` builds the executable without running it, and `-o` says where it goes.
with neither, metacarp prints the c it generated.

`--emit llvm` selects the llvm backend. it writes textual ir, or builds a
native executable under `-b` and `-x`:

```sh
./out/metacarp --emit llvm -o squares.ll examples/squares.carp
./out/metacarp --emit llvm -x examples/squares.carp
```

`--emit wasm` builds a wasm32-wasi module instead. metacarp generates the same
c, and clang compiles it for wasi. `-x` runs the module with a wasi runner, and
[usage](docs/usage.md#wasm) lists what clang needs for it:

```sh
./out/metacarp --emit wasm -x examples/squares.carp
# sum of squares of the even numbers in 1..10 = 220
```

without arguments, metacarp opens the repl:

```sh
./out/metacarp
```

the repl keeps definitions and typed results between inputs. it completes,
highlights and shows documentation while you type, and it can show the type,
the ownership plan and the generated code of what you entered. its
[readme](carp-repl/README.md) describes all of it.

`metacarp --help` lists the options, and `metacarp repl --help` lists the
repl's commands and keys.

`metacarp lsp` runs a language server on stdin and stdout, for editors that
speak the protocol. it checks each open file as the program it belongs to,
with core, through every phase, and publishes what each phase finds: reading,
expansion, resolution, type and ownership errors. it answers hover with what
the name under the cursor is, its type and its documentation, and completion
with the names that can be written there. it finds where a name is defined and
every place it is written, renames a name the project defines, lists the
definitions of a file, and shows the type of the function whose call is being
written. its [readme](carp-lsp/README.md) says which program a file is checked
as and what the server leaves out.

## as a library

`metacarp.carp` is the compiler as a library, and
`CarpCompiler.compile-source` is where to start. [carp-session](carp-session/README.md)
builds on it for editors and notebooks: it keeps a checked core in memory and
answers questions about types, ownership and completion while definitions
change. `gt.carp` is what a glamorous toolkit session loads.

## differences from the reference

- error messages are metacarp's own. the programs the reference's error tests
  expect to fail also fail here, with different text.
- returning a reference to a by-value parameter is an error. the reference
  accepts it, and the caller reads freed memory.
- giving away the value of a global is an error, because a global keeps its
  value: copy it with `@`. the reference accepts some of these, such as two
  `match`es on the same global, and the program aborts when it runs.
- a type that names nothing declared is an error where it is written. the
  reference reports it in the members of a type and leaves it to the c
  compiler elsewhere.
- there is no cross-compilation, except to wasm32-wasi with `--emit wasm`.
  `host-arch` and `host-os` are those of the machine the compiler was built on.
- `Project.config` takes every key the reference takes, and acts on
  [some of them](docs/usage.md#project-configuration).

## documentation

- [usage](docs/usage.md)
- [development](docs/development.md)
- [compiler architecture](docs/compiler-architecture.md)
- [invariants](docs/invariants.md)
- [the repl](carp-repl/README.md)
- [sessions](carp-session/README.md)
- [the llvm backend](carp-llvm-backend/README.md)

each compiler phase has its own directory with a readme.

## license

mit. see [LICENSE](LICENSE).
