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
