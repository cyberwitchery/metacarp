# development

## entry files

- `metacarp.carp` is the compiler as a library. it is the file a git load of
  this repository reads.
- `main.carp` is the program `metacarp`: the compiler with both backends, and
  the repl.
- `bootstrap.carp` is `main.carp` without the llvm backend and the repl. the
  reference compiler can build it, and it is only there to build `main.carp`
  from a fresh checkout.
- `gt.carp` is what a glamorous toolkit session loads: the compiler, the
  session layer and the views over both.

`driver.carp`, `driver-load.carp` and `driver-llvm.carp` hold the code of the
command line itself.

## building

`./scripts/run-assurance.sh bootstrap` builds `out/metacarp` from the current
source. it uses a seed to do so, which is a metacarp from an earlier build:
`CARP_SEED_COMPILER` if set, otherwise the `out/metacarp` that is already
there. the reference is only used when there is no seed, or when the seed is
too old to build the current source. then it builds `bootstrap.carp`, and that
builds `main.carp`.

## the fixed point

metacarp has to compile itself to the same result, however many times you
repeat it:

```sh
./out/metacarp -o gen1.c main.carp            # generation 1 emits itself
./out/metacarp -b -o gen2 main.carp           # and builds generation 2
./gen2 -o gen2.c main.carp                    # generation 2 emits itself
cmp gen1.c gen2.c
```

`scripts/check-fixed-point.sh` does this. it also builds generation 2 as
strict c99 and runs a program that generation 2 compiled.

## checks

`./scripts/run-assurance.sh` runs what ci runs, in groups:

- `phase` runs [angler](https://github.com/carpentry-org/angler) and
  [carp-fmt](https://github.com/carpentry-org/carp-fmt), then the test suite
  of every phase and of the session.
- `self` runs the reference compiler's test suite through metacarp, then the
  fixed point, a leak check on generation 2, a comparison of macro expansion
  against the reference, and the linkage test for `--library`.
- `sanitize` runs the reference's suite and the memory fixtures again with every
  generated program built under addresssanitizer.
- `llvm` runs the llvm backend's tests, and requires its memory fixtures to
  balance under both backends.

without an argument it runs `phase` and `self`. `./scripts/check-repl.sh` runs
the repl's tests, including the ones that type into a real terminal. the
header of each script lists the environment variables it reads.

## benchmarks

`bench/compiler-generations.sh` times the reference, generation 1 and
generation 2 on the same job, which is generating c for `bootstrap.carp`
(the entry the reference can build). it reports wall time, user time and peak
memory.

`bench/nbody-codegen.sh` compares the n-body benchmark against the reference.
the output has to match exactly, and it reports the runtime of both.

## where things are

source goes through these phases, and `carp-program` runs them up to inference.
each has its own directory and readme, and all but `carp-derive` have their own
tests:

```
carp-program     follows loads, runs the phases and keeps their results
carp-surface     parsing that loses nothing of the source text
carp-module      load forms: which file a load names
carp-expand      macro expansion, with carp-ct-env and carp-ct-eval
                 running compile-time code
carp-resolve     name resolution into the core representation (carp-ir)
carp-derive      generated declarations, such as accessors and copies
carp-infer       type inference (carp-types)
carp-specialize  interface selection and monomorphization
carp-ownership   ownership planning and borrow checking
carp-backend     lowering, and c emission (carp-c-abi for names)
carp-llvm-backend  llvm emission and the session jit
```

the batch compiler, sessions, the repl and the language server all work on a
`Program` from `carp-program`. `Program.derive` builds one from its inputs, and
`Program.with-inputs` returns a new version after an edit and reuses what the
edit cannot affect. `Program.with-instances` also specializes a program and
checks its ownership, for the language server. `driver-load.carp` reads the
files that loads refer to, and resolves git references. `carp-frontend` defines
the compile error, the source map and the typed module that lowering starts
from.

`carp-session` keeps a program in memory for editors and notebooks, and
`carp-lsp` is the language server. `carp-repl` is the terminal repl, and
`carp-views` is the view model it shares with glamorous toolkit. `carp-source`,
`carp-graph` and `carp-primitives` are small shared libraries.

`carp-ct-types` and `carp-ct-infer` are experiments in typing compile-time
code. nothing in the compiler calls them.

[compiler architecture](compiler-architecture.md) describes how the phases
hand work to each other, and [invariants](invariants.md) lists what has to
stay true for the compiler to be correct.
