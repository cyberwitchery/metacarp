# compiler phase boundaries

the compiler uses one preparation path and one concrete lowering path.
`CarpCompiler` remains the facade for existing callers; semantic passes live in
the libraries that own their inputs and invariants.

```mermaid
flowchart TD
    Loaded[loaded surface module] --> Frontend[CompilerFrontend: expand, resolve, validate, derive, infer]
    Frontend --> Annotated[AnnotatedModule: core plus inference]
    Annotated --> Types[type tooling]
    Annotated --> Planning[driver: specialization and ownership fixed point]
    Warm[warm session: resident core and normalized traces] --> Planning
    Planning --> Plans[ownership tooling]
    Planning --> Symbols[BackendSymbolSelection: native tables and echo plan]
    Symbols --> Lowering[BackendLower: ownership rewriting and lambda lifting]
    Lowering --> Backend[BackendModule]
    Backend --> C[c emission]
    Backend --> LLVM[llvm emission and jit publication]
```

## preparation

`carp-frontend/carp-frontend.carp` loads the reader, expansion, resolution,
inference, derivation, and validation libraries. it has no backend dependency.
batch lowering, library compilation, and ownership tooling call its common
`infer-module-with`. this path owns validation and phase-tagged diagnostics,
including the check for duplicate global identities after derivation.

derivation is separate from orchestration. its pass order remains semantic:
accessors precede copies, copies precede deletes, and generic string fallbacks
precede concrete generic closure. `DeriveContext` contains each invocation’s
identity policy and the ids of generated string functions. those fields no
longer live in process globals or require temporary global policy changes.
registered foreign-type derivation belongs to this same library.

concrete field-type instantiation belongs to `CoreInstantiation`, an optional
bridge between core ir and the type algebra. derivation, specialization, c
layout, and llvm layout share one structural walk. their variable lookup policies
retain distinct binding precedence, recovery, and diagnostics. binding storage
is borrowed; inference retains its own fresh-variable and lifetime conversion.
ownership classification uses this bridge too, preserving its variable-zero
recovery for unresolved declared types.

## owned handoffs

preparation consumes intermediate modules at function boundaries so an earlier
full-program representation does not remain alive through later phases.
`CoreIR.index-call-sites` consumes its input and replaces only functions,
values, and roots. the ten unchanged declaration arrays keep their storage.
a derivation preserving provenance returns its constructed module directly.
generic closure passes its owned module and optional inference base directly
to the preparation result builder. plain lowering likewise returns the backend
directly; incremental lowering builds the result that also owns an instance
cache. neither path relies on product-type patterns in the reference compiler.

`RefLift` belongs to ownership preparation. its source-map identity policy is
an explicit argument to `module-with-source-map`; the standalone `module`
entry uses owner-local generated ids. the pass no longer reads driver state.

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
its normalized types, dispatch memo, and worklist buckets are released before
ownership planning. context and work travel as separate references, so the
ownership checker can track their lifetimes. normalized-type slots are lazy
and untouched slots own no boxed types.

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

## inference and session storage

`carp-infer/analysis.carp` owns trace normalization, joining, and append-only
checkpoints. `NormalizedAnalysis` has no solver substitution. joining accepts
normalized inputs; joining raw results first applies each result’s own
substitution. ordinary batch inference retains its substitution unchanged.
the session caches normalized base analysis once and only normalizes its small
transient delta on warm lowering.

core storage likewise belongs to `CoreIR`. sessions coordinate core and inference
checkpoints and retract both after successful or failed transient lowering.
marks support nested append-only transactions on the same resident value;
they do not restore edits to pre-existing entries.

## state and compatibility

the compiler and session facade entry points retain their existing arguments
and results. internal derivation passes now require a `DeriveContext`, and
`CoreIR.index-call-sites` takes an owned module instead of a reference.

this establishes invocation-owned derivation state and read-only planning
analysis. other services still carry process state, including expansion,
resolution, specialization naming defaults, source maps, and backend emission. they still
require serialized invocations; this change does not make the whole compiler
concurrent.
