# metacarp

metacarp is a compiler for [carp](https://github.com/carp-lang/Carp), written
in carp. it reads carp source and emits c or llvm ir, builds and runs
executables, and has a terminal repl.

it compiles itself: the compiler it builds from its own source emits the same
c for that source as the compiler that built it. the test suite of the
reference compiler passes when run through it. it is not a drop-in replacement
for the reference, and the [differences](#differences-from-the-reference) are
listed below.

## install

the [releases](https://github.com/cyberwitchery/metacarp/releases) page has two
archives each for linux x86-64 and macos arm64, a full install and a partial
one. both need `clang`. the linux archives run on any x86-64 cpu and need glibc
2.38 or later, for example ubuntu 24.04 or debian 13.

`metacarp-<version>-<os>-<arch>.tar.gz` is the full install. its `bin/metacarp`
has both backends, the repl and the language server. it needs libedit and the
llvm (the required version is in the archive’s `PROVENANCE`, and on macos we
assume homebrew-installed llvm).

`carp-compiler-<version>-<os>-<arch>.tar.gz` is the partial install. its
`bin/carp-compiler` has the c backend only, so it runs without llvm. it does not
have the lsp or repl.

to install an archive, unpack it and add its `bin` to your `PATH`. set
`CARP_DIR` to the same directory, so the compiler finds the core that ships
with it:

```sh
mkdir -p ~/.local/opt/metacarp
tar xzf metacarp-<version>-<os>-<arch>.tar.gz -C ~/.local/opt/metacarp --strip-components 1
export PATH="$HOME/.local/opt/metacarp/bin:$PATH"
export CARP_DIR="$HOME/.local/opt/metacarp"
```

the two `export` lines go in your shell's startup file.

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

this gives you `out/metacarp`, which you install by copying it onto your
`PATH`. from then on metacarp rebuilds itself from the current source:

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
support the language server protocol. it checks each open file as part of the
program it belongs to, including core, and publishes the errors of every
phase: reading, expansion, resolution, type inference and ownership. it
supports hover (the kind, type and documentation of the name under the
cursor), completion, go to definition, find references and rename for names the
project defines, including types, modules and macros, document symbols and
signature help. its
[readme](carp-lsp/README.md) explains how the server chooses the program for a
file and lists the limitations.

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
- using a reference into a temporary after the branch or loop body that made the
  temporary is an error, for example `(f (if c (Pair.a &(make)) &other))`. the
  reference accepts it, and `f` reads the temporary after it is gone.
- the arguments of a call run from left to right. the reference runs arguments
  of type `()` after the others.
- moving a value out of a global is an error, because the global must still
  hold a value afterwards: copy it with `@`. the reference accepts some such
  programs, for example two `match`es on the same global, and they abort at
  run time.
- a `register`ed c function that takes a function can only be called directly.
  using it as a value is an error: wrap the call in a function. the reference
  accepts some such programs, and they crash when the value is called.
- `str` and `prn` of a type print a member of type `()` as `()`, for example
  `(Just ())`. the reference leaves such a member out.
- a type name that is not declared is an error at the place it is used. the
  reference reports this only in the members of a type; elsewhere the error
  comes from the c compiler.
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
