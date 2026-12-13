# compiler phase boundaries

the compiler uses one preparation path, the program, and one concrete lowering
path. `CarpCompiler` is the facade for callers; semantic passes live in the
libraries that own their inputs and invariants.

```mermaid
flowchart TD
    Inputs[inputs: files and cells, in order] --> Program[Program: read, expand, declare, resolve, derive, infer]
    Program --> Queries[ProgramQuery: editor questions]
    Program --> Annotated[AnnotatedModule: core plus inference]
    Annotated --> Planning[driver: specialization and ownership fixed point]
    Planning --> Plans[ownership tooling]
    Planning --> Symbols[BackendSymbolSelection: native tables and echo plan]
    Symbols --> Lowering[BackendLower: ownership rewriting and lambda lifting]
    Lowering --> Backend[BackendModule]
    Backend --> C[c emission]
    Backend --> LLVM[llvm emission and jit publication]
```

## preparation

`carp-program` builds a program from its inputs: it reads them, follows their
loads, expands them a unit at a time (a top-level form, or one form of the
body of a module written with a name), collects their declarations, resolves each
definition, derives what the types need, and infers. every phase goes on after
errors and keeps what it found per input, form and definition, and
`Program.with-inputs` keeps what an edit does not touch (see
`carp-program/README.md`). the batch compiler (`load-program` in
`driver-load.carp`), sessions, the REPL and the language server all start here.
`CarpCompiler.annotate-program` turns a program without diagnostics into an
`AnnotatedModule` for lowering. `carp-frontend` keeps the source map and
phase-tagged errors the drivers print.

derivation is separate from orchestration. `Derive.type-definitions` derives
one type at a time, from facts about the whole program, and the program keeps
what each type derives with the type. registered foreign-type derivation
belongs to this same library.

concrete field-type instantiation belongs to `CoreInstantiation`, an optional
bridge between core ir and the type algebra. derivation, specialization, c
layout, and llvm layout share one structural walk. their variable lookup policies
retain distinct binding precedence, recovery, and diagnostics. binding storage
is borrowed; inference retains its own fresh-variable and lifetime conversion.

## owned handoffs

the program keeps its records, not a module: `Program.annotated` assembles the
module for lowering from them once per compile, and the phases after it consume
intermediate modules at function boundaries, so an earlier full-program
representation does not stay alive through later phases. plain lowering
returns the backend directly; incremental lowering builds the result that also
owns an instance cache.

`RefLift` belongs to ownership preparation. the locals it makes take fresh ids,
and it reads no driver state.

backend lowering retains lambda lifting's module and closure array in their
owned pair. cleanup borrows the pair's fields and replaces each body expression
in its existing record, releasing the
previous tree before the next body. body and closure arrays, signatures,
parameters, capture descriptions, and specialization metadata retain their
storage. root rewriting replaces only the root array.

ordinary functions and lifted closures share parameter/local delete partitioning,
array hoisting, and cleanup insertion. context selection still distinguishes
generic closure instances, and only parameter deletes at the body root become
exit cleanup. the public lowering entry points continue to borrow their inputs.

binding deletes are resolved once before rewriting, separating fallible symbol
resolution from body, root, and closure transformation. cleanup uses the same
stable integer-position grouping as specialization, so each concrete context
selects its own deletes without scanning the complete ownership action list.
negative contexts retain the original action order across all contexts. the
resolved plan and its index are released before backend materialization.

## planning and emission

the driver creates one `SpecializeContext` for each fixed core/inference
input and shares its indexes across named roots, ownership-closure rounds,
and echo demands. each specialization call owns temporary work separately:
its instance buckets, trace positions and dispatch memo are released before
ownership planning. context and work travel as separate references, so the
ownership checker can track their lifetimes.

the driver owns the specialization/ownership fixed point. ownership reports
concrete delete requirements; capture analysis adds copier and deleter demands
for owned closure environments. `SpecializationDemands` owns separate type-key
sets and ordered copier and deleter requests for that closure. each accepted
request is constructed once and retained across rounds. specialization borrows
the streams and appends them directly to its work queue, followed by named
seeds. capture analysis submits borrowed types to the same accumulator without
building another deduplicated type array. the driver still owns convergence;
neither ownership nor specialization starts another closure loop.

`ConcretePlan` retains the complete specialization result alongside its
ownership plan and accepted echo type keys. its module and instance-cache
accessors borrow fields from that owner. reference lifting replaces the module
in the retained result before ownership planning.
echo augmentation consumes this plan and returns it directly when no echo
demands exist. backend symbol selection resolves the final native tables and
echo plan once. lowering borrows the symbols and concrete plan. plain lowering
returns its backend directly; incremental lowering copies the retained cache
into its separately owned `IncrementalLowering` result. ownership tooling uses
the same closure entry point.

`BackendSymbolSelection` owns this selection policy. it indexes the complete
identity of each implementation reference, combining its copier, deleter, and
string roles, then walks concrete instances once. the temporary index is
released before lowering. deleters retain unary argument keys, copiers retain
return keys, and echo retains instance order and its actual borrowing convention.
the driver collects accepted echo keys without retaining `MonoType` copies or
re-keying every prior echo type at each root.

`PatternTyping` owns constructor-driven pattern payload types and masked
binding of ignored slots. ownership obtains bound and ignored types together,
so a by-value branch traverses its pattern and copies its scrutinee type once.
lowering requests only ignored slots. the specialization pattern entry points
remain compatibility facades; the shared library loads without specialization.

`CaptureAnalysis` borrows the concrete ir and finds free local bindings. it is
shared by the driver and lambda lifter. planning runs it once per fixed-point
iteration, without creating lifted bodies, closure constructors, or native
symbols. actual lambda lifting happens during backend lowering. c and llvm
continue to consume the existing `BackendModule`; no additional emission ir
or generated schema was added.

c expression rendering borrows its `BackendModule` through recursive calls.
constructors and managed-symbol tables come from that module, including when
rendering function sections directly. lowering no longer seeds a c copier
global, and translation-unit rendering no longer copies deleters into one.
`CAbi.symbol-for-key` and `symbol-for-type` own native table lookup, preserving
exact keys, last-entry precedence, and raw symbols. c identifier normalization
remains in the renderer; llvm and planning use the same lookup policy.

`BackendLineMap` owns location lookup for both backends. c reads the map from
its borrowed module, including standalone function and constructor sections.
rendering another module cannot replace those locations or enable directives
for an unmapped module. the c emitter no longer copies three map arrays or
keeps a global enable flag and unused last-location cursor. llvm still owns
its separate per-emission debug caches and map snapshot.

batch, rooted library, and incremental lowering use the same ownership closure,
echo augmentation, symbol resolution, and backend handoff. their differences
are explicit roots, known concrete instances, and echo policy.

## program storage

a program keeps each definition's types on its record, with no substitution
left to apply, so records inferred in different runs combine as they are
(`Program.inferred-module`). versions of a program share the records an edit
did not touch, by `Rc`, and nothing changes a record once a program holds it. a
session is a program and the inputs committed to it; a query derives a program
with its cell added and drops it.

ids are unique in the process (`CoreIR.fresh-id!`); a global keeps its id from
one version of a program to the next (`CoreIR.global-id`). no c name is built
from an id, so a program compiles to the same c whatever the process did
before.

## state

services still carry process state, including expansion, resolution's
per-definition records, specialization naming defaults, source maps, and
backend emission. they require serialized invocations; the compiler is not
concurrent.
