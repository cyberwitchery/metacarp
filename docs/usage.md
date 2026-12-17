# usage

`metacarp --help` lists the options. this page covers what the help text
leaves out.

## core

metacarp finds the standard library the way the reference does: `--core <dir>`
if you give it, otherwise `$CARP_DIR/core`. `--no-core` skips loading it, for
programs that use nothing from it:

```sh
./out/metacarp --no-core examples/hello.carp \
  | clang -x c -I "$CARP_DIR/core" -o hello -
./hello
# OK
```

`-b` and `-x` need core even with `--no-core`, because linking uses the
runtime headers that ship with it.

## packages

`load` resolves names like the reference: as given, then relative to the
loading file, then in core. git references are fetched into
`~/.cache/carp/libs` the first time they are loaded.

`--package-override <git-reference>=<source.carp>` uses a local file in place
of a package for one run, which helps when you work on a package and its user
at the same time. `CARP_PACKAGE_OVERRIDES` holds a list of the same, one per
line.

## project configuration

`Project.config` and `Project.get-config` take the reference's keys and
defaults. metacarp acts on these:

- `title` and `output-directory`: `-b` writes `<output-directory>/<title>`,
  which is `out/Untitled` unless you set them or pass `-o`.
- `cflag`, `libflag` and `pkgconfigflag`: they reach clang together with what
  `add-cflag`, `add-lib` and `add-pkg` add.

the other keys are stored and can be read back, but change nothing.

## libraries

`--library` emits a c translation unit without `main`, to build a shared or
static library from. its roots are the public definitions of the input file,
and private helpers come along when a root uses them. a public definition that
cannot be compiled on its own, such as a generic function, is an error. so is
a top-level expression that does something, because nothing would run it.
globals are initialized in a constructor that runs when the library is loaded,
and `System.args` is empty.

only the roots are exported. everything else the unit defines is `static`, so
two carp libraries in one program keep their own code and data. core's c
headers, and any c the library includes, still define functions of their own.
build a shared library with `-fvisibility=hidden` to keep those inside it.
static archives have no such switch, and two of them in one program clash on
what those headers define.

## output for tools

`--annotate` prints the inferred types of definitions, top-level expressions
and locals as json. `--ownership` prints the plan of moves, borrows and
deletes in the same way. an editor that wants these while the source changes
should use [carp-session](../carp-session/README.md), which keeps core loaded
between questions.

## wasm

`--emit wasm` builds a wasm32-wasi module with the c backend: metacarp
generates the same c, and clang compiles it for wasi. `-b` writes the module,
by default to the project's binary path with `.wasm` appended. so does a run
with neither `-b` nor `-x`, since there is no wasm text to print. `-x` runs the
module with a wasi runner: the command in `CARP_WASM_RUNNER`, or else the first
of `wasmtime`, `wasmer`, `wasmedge` and `wasm3` on the `PATH`. `--emit wasm`
cannot be combined with `--library`.

```sh
./out/metacarp --emit wasm -b -o squares.wasm examples/squares.carp
wasmtime squares.wasm
# sum of squares of the even numbers in 1..10 = 220
```

clang needs wasi-libc, the wasm32 builtins of compiler-rt, and wasm-ld. on
macos, homebrew's `llvm`, `lld`, `wasi-libc` and `wasi-runtimes` have them,
with homebrew's clang ahead of apple's on the `PATH`. on ubuntu, they are
`wasi-libc`, `libclang-rt-dev-wasm32` and `lld`, or the versions of the last
two that match your clang. current wasi-libc installs its headers for the
target `wasm32-wasip1`, and older ones, such as ubuntu 24.04's, for
`wasm32-wasi`, so metacarp asks clang which of the two it finds.

at compile time the target is `wasm32-wasi-unknown`: `Project.get-config
"target"` returns it, and core's `target-os` is `"wasi"`. core treats every
target that is not windows as posix and includes `sys/wait.h` and `signal.h`
for it. wasi-libc has no `sys/wait.h`, so metacarp gives clang an empty one,
searched after wasi-libc's own headers, and builds with wasi-libc's signal
emulation. a program that calls a posix function wasi lacks, such as
`System.fork`, still fails to build.
