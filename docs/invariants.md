# Invariant and danger map

This is for maintainers. It is not an architecture overview. It lists the
cross-module contracts where a locally reasonable change breaks something far
away. Entries name functions and tests, not line numbers.

Each entry is tagged:

- **[semantic]**: a true invariant of the language or of compiler semantics. It
  cannot be designed away, only enforced better.
- **[implementation]**: a contract of the current design. A redesign could
  remove it, but until then it binds.
- **[accident]**: looks like an invariant and is residue. It is safe to change
  deliberately and dangerous to change accidentally.

---

## Identity

### 1. Expression ids survive every rewrite; synthesized nodes never collide with real ones [implementation]

**Invariant.** Every rewrite from `CoreExpr` through `SpecializedExpr` to
backend lowering copies the node's id. Nodes synthesized after resolution use
`-1` or draw from an allocator seeded past the module's watermark:
`seed-backend-locals!` counts down from below the lowest real local, and
`*hoist-serial*` is raised above every specialized global id.

**Participants.** carp-ir (`CoreIR.renumber`, `CoreIR.index-call-sites`,
`identify-generated`), carp-infer (node types keyed by owner and id),
carp-specialize (calls resolved by id), carp-ownership (`OwnershipAction`
sites, duplicate-id rejection per context), carp-backend (`ScopeDelete.site`,
match-temp naming), the source map (`backend-line-map` and `BackendLineMap`
lookups, keyed by id), carp-session provenance (`CoreProvenance.node-span`).

**Why.** Ids are the only cross-phase join key. Types, spans, ownership
actions and line directives all attach by id. The IR carries none of them.

**Failure mode.** A pass that clones a subtree without renumbering: ownership
rejects duplicates within a context, which is loud, but the source map and
session span lookups return the first match. The debugger points at the wrong
line, session reports carry the wrong span, and no gate fires. A pass that
renumbers real nodes detaches session identity reuse and `#line` mapping in the
same silent way.

**Enforced by.** Validation for globals only (`CoreIR.duplicate-global-id`, per
category), ownership's per-context uniqueness check, and otherwise convention.
`ScopeDelete.site` exists because a `set!`-site delete and a let-scope delete
on the same binder are different sites with one binder id.

**Before changing, inspect.** `Ownership.prepare`'s id validation,
`cleanup-for`'s matching on binder and site, `backend-line-map`,
`Resolve.module-with-provenance-against-reusing`, `identify-generated`.

### 2. Id ranges must never carry semantics [implementation]

**Invariant.** No behavior may branch on the numeric range of an id.
Provenance lives in explicit registries, such as
`DeriveContext.fallback-str-ids` in carp-derive.

**Failure mode.** A range check ties correctness to the allocation strategy.
Any allocator change then changes semantics between builds.

**Enforced by.** Convention only.

**Before changing.** Grep for comparisons against large integer literals near
id handling, and check `fallback-str-ids` and any new provenance registry.

### 3. Cross-category id sharing is identity, not duplication [implementation]

**Invariant.** A constructor declaration and its callable share one id on
purpose. `duplicate-global-id` checks per category only.

**Failure mode.** Making the validator check globally rejects every
constructor. Extending id sharing to a new category without updating the
validator's category map disables the check there, silently.

**Enforced by.** The carp-ir suite, which asserts cross-category sharing as
identity.

### 4. Allocation order is part of the ABI [implementation]

**Invariant.** Ids reach C symbol names: local names, hoist serials and
mangles. Id allocation therefore has to be deterministic, and the
byte-identical fixed point of generations 2 and 3
(`scripts/check-fixed-point.sh`) is a determinism gate over the whole compiler.

**Failure mode.** Any nondeterministic iteration or allocation shows up as a
fixed-point failure. A change that perturbs an early id renames every
downstream symbol.

**Enforced by.** The fixed point, on every commit and on two operating systems.

**Before changing** any allocator: run `run-assurance.sh self`, not only the
phase suites.

---

## Inference

### 5. Merged inference results carry an empty substitution; every trace is normalized by the run that produced it [implementation]

**Invariant.** An `InferredModule` handed to the back half
(`CarpCompiler.compile-inferred-module-with`) that was merged from several
inference runs contains no trace type that still needs a substitution. Its
`substitution` field is empty by construction. `InferenceAnalysis.normalize`
and `InferenceAnalysis.append` in `carp-infer/analysis.carp` own this merge
boundary. `NormalizedAnalysis` has no substitution and is the only input
`append` accepts.

**Why.** Batch code in carp-specialize, and the
`SpecializeWork.normalized-node-types` memo, repair raw traces by applying
`InferredModule.substitution`. For a merged module that is empty, and
`Type.apply`'s fast path for an empty substitution makes the omission silent.

**Failure mode.** Traces that keep solver variables specialize fine until a
later commit makes a dormant polymorphic definition reachable. Then they fail
with an unresolved-variable or non-concrete rejection, far from the mistake.

**Enforced by.** The `NormalizedAnalysis` input type, the independent solver
space test in `carp-infer/test/analysis.carp`, and
`emits-after-committed-empty-map?` in `carp-session/test/core.carp`.

**Before changing.** Anything that caches or persists a trace type across a
merge boundary, `InferenceAnalysis.with-environment`, `session-analysis`, and
the `InferenceAnalysis.append-inferred` call in the session's `finish-overlay`.

`Infer.module-from-base` (see 10) is not a merge in this sense. It continues
the base's run: the solver starts from the base's substitution and the
variable counter from the base's next unused variable, so the traces of both
halves live in one variable space and the result's substitution extends the
base's. That is what lets it keep the base's traces raw. Joining two runs that
each started at variable 0 is a merge, and goes through the path above.

### 6. The normalized-base memo is valid only because the base is immutable and `set-overlay!` is the only overlay mutation point [implementation]

**Participants.** `CompilerSession.analysis` (a one-slot cache), `set-overlay!`
and `prepare-emit`.

**Failure mode.** A feature that patches the base in place, or a second
overlay mutation path that skips `set-overlay!`, serves stale normalized
traces. That is the failure of entry 5 through a new door.

**Enforced by.** Convention and the docstrings.

**Before changing.** Every `Array.aset!` on `CompilerSession.overlay`.

### 7. The value restriction: only syntactic values generalize in lets [semantic]

**Invariant.** `generalizable-value?` in carp-infer restricts let
generalization to literals, lambdas and references. Application results get
monomorphic schemes.

**Why.** Without it, `(let [na (allocate n)] ...)` generalizes to
`forall a. (Array a)`, every use instantiates a fresh element variable, and
element sharing in a mutable array breaks.

**Enforced by.** Code, and the higher-order and `copy-map` fixtures. This is
standard Hindley-Milner and must not be simplified away.

### 8. Recorded call types reflect solver state after the arguments unify [implementation]

**Invariant.** The callee type recorded per `CallSite` is taken after the
solver bindings of the argument unifications apply (the `Type.solver-apply-at`
wrap in carp-infer's call case).

**Failure mode.** Specialization monomorphizes against a stale signature, a
closure's return type never propagates, and the error is "backend function
signature is not concrete", at a distance.

**Enforced by.** Code, and the higher-order and `copy-map` fixtures.

### 9. Derived deleters carry a `CoreSignature`; derived copiers must not [implementation]

**Invariant.** `Derive.deletes` attaches a `CoreSignature (Fn [T] Unit)` to
each generated deleter, because `OwnershipClassify.signature-arg0` reads
signatures and builtins to build the owned-facts table. `Derive.copies`
attaches none: a generated signature would pin a concrete reference lifetime
that cannot unify with the lifetime variable of the `copy` interface. The
instance is pinned by a `(the (Ref T))`-style `Annotation` on the match
scrutinee instead.

**Failure mode, in both directions.** With a signature on copiers, every
generic copier fails with "cannot unify X with reference". Without the
deleters' signature, the facts table stops seeing derived deleters, the types
classify as unmanaged, and the program leaks with no diagnostic.

**Enforced by.** Nothing mechanical. `derives-generic-deftype-copier?` and
`derives-generic-deftype-deleter?` fail on the loud direction. The leak
direction only trips the memory suites.

**Before changing.** The sources `signature-arg0` reads (builtins and
signatures), `infer-annotation`, and the `Annotation` case of
`managed-renderable?` in the backend.

### 10. The main inference builds on the one `close-generics` ran; that holds only while `close-generics` only adds [implementation]

`close-generics` infers the module to discover the generic instances it needs,
then adds per-instance copies, deletes and strs. It hands that inference back
(`Infer.module-resumable`, an `InferenceBase`) beside the module, and the
frontend (`infer-owned-base`) infers only the additions on top of it with
`Infer.module-from-base`. This is sound only while everything `close-generics`
returns that was in its input is unchanged: the same functions, values and
top-level expressions, with the same expression ids. The ids hold because its
`finish-indexing` renumbers owner-locally and its input is already numbered
that way (see 1), so renumbering again changes nothing. A pass added after
`close-generics`, or a change that makes it rewrite an existing definition,
breaks this silently: the main pass would keep types inferred for a body that
no longer exists.

One change is allowed and checked: an addition can take over a builtin's id
(`instance-copier!` replaces a generic `X.copy` builtin with a concrete
function under the same reference). Code that refers to that builtin may then
infer differently, so when an existing definition, a top-level expression or
an overload candidate mentions a taken-over id, `module-from-base` infers the
whole module instead. A source-mapped build gets no base: `identify-generated`
renumbers generated nodes after `close-generics` inferred them.

**Enforced by.** `infers-additions-on-a-base?` and
`reinfers-what-a-taken-over-builtin-changes?` in the infer suite, and
byte-identical self-compile output against a full second inference.

### 11. An overload choice is filtered again only when the solver has changed its type or a candidate's [implementation]

`settle-open-choices!` keeps a choice's fitting candidates
(`TypeChoice.filtered`) and skips filtering it again while
`Type.solver-changes?` says the solver has touched neither the choice's type
nor any kept candidate's (`candidates-unchanged?`). Both matter: a candidate
inferred in the same recursive group as the call still has a placeholder type
when the choice is first filtered, so it fits anything, and binding the
placeholder later can make it stop fitting while the choice's own type stays
put. Watching only the choice's type keeps such a candidate, and an overload
the reference resolves comes out ambiguous. A fit check that starts reading
anything else needs the skip widened to cover it.

**Enforced by.** `overload-choice-refiltered-when-a-candidate-settles?` in the
integration suite.

---

## Derivation, specialization and ownership

### 12. Derive pass order is semantic: copies before deletes, strs before `close-generics` [implementation]

**Invariant.** `derive-core-using` in carp-frontend runs typedefs, accessors,
pair-refs, copies, deletes, strs and `close-generics`, in that order.
`Derive.derive-target-keys` excludes types that already have a deleter, so
running deletes first suppresses copier generation. Strs precede
`close-generics` so the generic fallback exists while per-instance strs win
dispatch.

**Failure mode.** A reordering compiles clean. It produces shallow-aliasing
copies, which double-free once branch deletes fire, or generic `str` output
with no fields.

**Enforced by.** Construction order. The integration copier and deleter tests
catch the loud half.

**Before changing.** The exclusion logic of `derive-target-keys`, and the
dispatch between the fallback `str` and the per-instance ones.

### 13. Ownership reports; only the driver iterates [implementation]

**Invariant.** `Ownership.prepare` never calls specialization. Requirements
(`DeleteFunction[T]`, and copier and deleter demands for owned closure
captures) are data. The `specialize-closed-known` fixed point in
`metacarp.carp` is the only loop, and it terminates because requirement types
deduplicate by `CAbi.type-key` into a finite set.

**Failure mode.** Ownership calling into specialization brings back the phase
cycle the design exists to prevent. A requirement generator that mints a
different instance each round, which is anything not closed under the
substitution that discovered it, loops forever: there is no iteration cap and
no cycle detector. A non-regular recursive type does exactly that. With

```clojure
(deftype (Nest a) (Flat [a]) (Deep [(Box (Nest (Pair a a)))]))
```

and one use, the compiler does not terminate.

**Enforced by.** The architecture, and `plans-delete-requirement?`,
`specializes-delete-on-demand?` and the managed-demand tests.

**Before changing.** `SpecializationDemands`, `require-captures!`, the
deduplication by ABI key, and the queue order of deleters, copiers and seeds.

### 14. Every array of managed elements that reaches a delete site has its deep deleter demanded; the sentinel is for unmanaged elements only [implementation]

**Invariant.** `CAbi.symbol-for-key` consults the selected module table first.
The `__carp_array_free` sentinel, a shallow `CARP_FREE(data)`, is used only on
a miss. This is sound because the ownership fixed point demands an
`ArrayDelete` instance for every array type with managed elements, so the
table always hits for those.

**Failure mode.** A miss for `(Array String)` frees the array shallowly and
every element leaks, with no diagnostic.

**Enforced by.** `deep-deletes-managed-array-element-payloads?` in
`test/metacarp.carp`, which covers let-bound and hoisted sites.

**Before changing.** The keying in `BackendSymbolSelection.for-module`,
`array-free-symbol`, and every use of the sentinel in both backends.

### 15. Symbol tables key asymmetrically: deleters by argument type, copiers by return type [implementation]

`BackendSymbolSelection.for-module` keys deleters by the type key of the
argument and copiers by the type key of the return value, because `copy` takes
a reference and returns the owned value. Making the two consistent empties one
table. Everything still compiles, and closures stop deep-copying captures or
deletes stop resolving. The closure-capture and copier integration tests
enforce it. Read both selection branches together.

### 16. A deleter declared once for every instance of a type is keyed generically [implementation]

`(sig delete (Fn [(Box a)] ()))` records the ownership fact under the key of
`(Box a)`, not of any instance, so `managed-mono?` asks `CAbi.generic-key` as
well as the instance key. Without it `(Box Int)`, a heap cell no field accounts
for, classifies as unmanaged and nothing frees it. No gate on the compiler
catches that, because the leak is in the compiled program.

**Enforced by.** `deletes-generically-declared-owners?` in the integration
suite.

### 17. A consuming move of a local that was already moved is rejected [semantic]

`state-mark-moved-checked` in carp-ownership flags a second consuming move of
an owned local, and the two-pass analysis of `while` puts a move carried
around a loop on the same check. Both `(do (consume w) (consume w))` and
`(while (flip) (consume w))` are errors, as in the reference. The mark a `let`
makes when its scope ends uses the unchecked variant on purpose: a local dying
after it was consumed is the normal case.

**Enforced by.** `rejects-sequential-move-after-move?` and
`rejects-loop-carried-move?` in `test/metacarp.carp`. The reference suite does
not cover this, because its use-after-move tests all use a reference after the
move.

### 18. A specialization context belongs to one fixed input [implementation]

`Specialize.prepare` builds a `SpecializeContext` from one core module and one
inferred module: the scheme index, the owner and call buckets over the
inference traces, and the implementations grouped by interface. Nothing checks
that a later call passes the same pair, and no entry falls back to a scan when
they differ. A context used against a different core or inferred module (one
that a cell has since appended to, or another module entirely) answers
positions into arrays it was not built from, which the suites would show as a
wrong type or a wrong dispatch, not as a crash. A caller that keeps a context
across calls has to drop it whenever either input changes. The session drops
its cached one with the resident lowering views.

Per-call state lives in `SpecializeWork`, made by each entry and released
before it returns: the indexed module solver, the normalized node-type slots,
the per-owner trace positions and the interface dispatch memo. The memo is
keyed by the interface id and an exact spelling of the call type, and the key
must tell apart every pair of types unification does. `Type.render` cannot
serve: it drops lifetimes and renames variables by order of appearance.

Do not memoize `normalize-call` by `CallSite.id`. Expression and call ids
repeat across owners, which is why the work record's trace positions are
rebuilt per owner, so an id-keyed memo returns one function's type for
another's call. The specialize suites catch it.

The worklist also records each new instance's dependencies, in instance
order, and materialization reads them back by position instead of calling
`dependencies-for` again. A new way to append an instance has to append its
dependencies too, or materialization pairs every later instance with the wrong
calls.

---

## Primitive lowering

### 19. One lowering authority per primitive; a renderer arm must mean the same as the definition it bypasses [implementation]

**Invariant.** Call-site lowering knowledge lives in two places: the registry
(`PrimitiveLowering.ParameterizedTemplate` payloads, `template-c-for` source
templates, externals) and the id-keyed `cond` in the `GlobalCall` case of
`render-value-expression` in `carp-backend/carp-c-expressions.carp`. An arm
fires regardless of what the declaration table holds. Adding an arm for a
primitive that has a template is therefore sound only if the arm means exactly
what calling the template means.

**Failure mode.** An inline shallow `CARP_FREE` arm for `Array.delete`
overrides the deep template for the array field of every derived deleter.
There is no diagnostic. It shows only as leaked memory (see 14).

**Enforced by.** Nothing mechanical. Partial guards are
`never-silently-defers-primitive-value-lowering?` and the codegen check in
`bench/nbody-codegen.sh`. Treat the `cond` as a second registry.

**Before adding or changing a primitive.** The ids the `cond` matches, the
names `template-c-for` knows in carp-primitives, and the `PrimitiveTemplate`
descriptors.

### 20. The dispatch for `length` is written twice and must stay identical [implementation]

The arm in `carp-c-expressions.carp` lowers `Array.length`,
`StaticArray.length` and the string and pattern lengths inline (`strlen` for
String and Pattern, `.len` otherwise, with variants behind a reference). The
`CollectionLength` template body in `carp-c-declarations.carp` mirrors it, and
says so in a comment. The template exists only for references in value
position, such as `&Array.length` passed to a higher-order function. Call
sites always take the arm. Editing one without the other makes value-position
and call-site lengths differ for String and Pattern, which is the failure of
entry 19 at a smaller scale. Only the two comments enforce it.

### 21. Arm-only primitives have prototypes and no bodies; using one as a value must keep being rejected [implementation]

`prototype` in `carp-c-declarations.carp` emits a declaration for plain
intrinsics, and nothing defines them. A reference to one in value position is
rejected in the backend today. If a change lets such a reference reach
emission, the result is a link error, which the suites that assert on emitted
strings cannot see. `never-silently-defers-primitive-value-lowering?` encodes
the rule: reject, or emit a definition. To make `&Array.unsafe-nth` work,
follow the `length` pattern (20), not an exemption.

---

## C names and layout

### 22. C type names and record layout are the reference's, because Core writes them by hand [semantic]

Core's own C templates name generated types and their members directly:
`Box.from-ptr` is `"Box__$a $NAME($a* p)"` with a body that writes `b.data`.
So the C name of a nominal application (`CAbi.nominal-name`: `Box__int`,
`Pair__int_String`, pointers mangled `_MUL_` in argument position) and the
layout of a record (flat, its own field names, no union and no tag) are ABI,
not internal choices. A structural key that only has to be unique cannot
serve, because the templates were written against the reference's spelling.
Sum types keep the tagged union (`data` and `tag`), which no template names.
The C and LLVM layouts must agree here too: the LLVM backend links its objects
against the same `deftemplate` C, and its single-variant struct `{ {fields} }`
matches the flat record because a one-member wrapper adds no padding.

**Enforced by.** `parameterized-nominal-names-follow-the-reference?` in the
c-abi suite, `lays-records-out-flat?` in the integration suite, and the
reference suite itself: the reference's `test/box.carp` does not compile if
either diverges.

---

## Resolution

### 23. Resolve's per-resolution state resets in `module-inner`, not at the entries [implementation]

`*private-names*`, `*type-decl-stamp*`, `*type-decl-events*`,
`*resolve-stamp*`, `*local-binder-serial*` and the global-name index all
belong to one resolution. They reset in the preamble of `module-inner`, which
is the funnel all five public entries pass through: `module`,
`module-with-provenance`, `module-with-provenance-against`, `-against-reusing`
and `-seeded`. Resetting at the entries instead leaves whichever one is added
or overlooked next reading the previous resolution's state.

`*local-binder-serial*` matters beyond resolution. Local binder ids are built
from it and reach C symbol names, so a serial that outlived one resolution
would make the bytes emitted for a cell depend on what the process did before.
The cost of resetting is that locals from different resolution runs can share
ids. That is harmless downstream, where locals are scoped to a body, except
for `CoreProvenance.binding-span` joins across runs, which are keyed by id,
name and global and can pick the wrong span in a diagnostic.

**Enforced by.** `cross-session-emits-are-deterministic?` in the session suite.
Enforcement is narrow, and worth knowing before adding per-resolution state: a
cold process resolves exactly once, so the fixed point and the reference suite
cannot see stale state at all. The session tests in the phase suites are the
only gate that resolves twice in one process.

### 24. A definition shadows the binding its type derived; the derived binding still exists [semantic]

`(deftype (Box a) [data (Ptr a)])` derives `Box.init` from the field, and Core
then defines a value-taking `Box.init` over it. The reference lets the later
definition win the name while the type keeps its constructor. Here that is two
different lookups: `global-by-name` (the last of a name, so `derived-binding`
re-asserts the definition after the derived entry) and `constructor-binding`
(the constructor's own entry among the bindings the type declarations
produced), which is what a generated accessor or deleter body destructures
through and needs a scheme for. Only a name the module defines shadows
(`*definition-names*`): a compiler-provided primitive of the same name, such as
`Pair.a`, is not a definition and must not take the name from the derived
accessor.

**Enforced by.** `definition-shadows-the-derived-constructor?` in the resolve
suite.

---

## Compile-time language

### 25. `ExpandConfig.init [@"Dynamic"]` is required at every driver that loads Core [implementation]

The sites are the `ExpandConfig.init` calls in `driver.carp` and
`driver-llvm.carp`, and `Session.create` in carp-session. Marking `Dynamic` a
prelude is what lets the helpers of quasiquote (`reduce`, `map`,
`collect-into`, which live in Core's List and Dynamic modules) resolve bare
inside macro expansions. A new driver that forgets it fails with "unknown
binding `reduce`", only for macros that use a backtick, far from the omission.
`loads-real-core-gensym?` in `test/metacarp.carp` and the expand suites
enforce it for the existing drivers. A new driver has no guard until it copies
the configuration.

### 26. There are two compile-time file stacks, and they are not interchangeable [implementation]

`*ct-load-stack*` drives the meaning of `current-file` and `relative-to`
through the `Unsafe.load-stack` builtin. `*ct-step-files*` attributes trace
steps. Both are in carp-ct-eval, and their docs say which is which. Using one
for the other breaks relative loads inside macros from another file, or
attributes trace steps to the wrong file. The session's macro-provenance tests
(`macro-generated-errors-anchor-to-invocations?` and its neighbours) enforce
it.

### 27. Compile-time dispatch order is the reference's: builtins beat definitions of the same name [semantic]

`apply-builtin` runs before environment lookup, in `run-call-values`, and a
macro bound to the same name still beats both. There is one call path, so the
rule holds in one place. carp-ct-infer keeps its own `builtin?` table, which
encodes the same rule by hand. Reordering "to respect user definitions"
diverges from the reference's macro semantics. The expansion diff has a small
corpus and may not catch that. `carp-ct-infer/corpus/oracle.carp` would, and
no CI job runs it.

Compile-time strings are indexed by Unicode character, as in the reference's
`Commands.hs`, while runtime strings are indexed by byte. These asymmetries
are the reference's and are not ours to normalize.

### 28. Transient expansion runs against a copy of the snapshot [implementation]

Expanding against an `ExpandSnapshot` copies it and leaves it unchanged, so
compile-time `set!` effects and failures in transient source cannot change the
warm base. This one property is what makes every session query transactional.
`warm-cells-are-transactional-and-spanned?` and
`warm-expansion-queries-are-transactional?` enforce it. Any new mutable
compile-time state threaded into expansion has to be added to the snapshot's
copy path, or those tests fail.

### 29. Compile-time arithmetic is the reference's [semantic]

The evaluator mirrors the reference (`commandArith`, `commandDiv` and
`commandRound` in `Commands.hs`, `promoteNumber` in `Types.hs`): `CtNumber`
has an integral and a floating domain, with width promotion in the order Byte,
Int, Long, Float, Double. Integral `/` is floor division, which Core's dynamic
`imod` depends on. `round` rounds half to even and passes integral values
through at their width. There are no builtin arms for `mod`, `neg`, `inc` and
`dec`, so Core's own dynamic definitions run. The surface printer renders
whole-number floats as `3.0f` and non-finite doubles as `Infinity`,
`-Infinity` and `NaN`, because compile-time `str` makes the spelling
observable.

**Enforced by.** `test/expansion-corpus/numeric-promotion.carp` in the
expansion diff, and `expands-float-macro-arithmetic?` in the integration
suite.

### 30. Inline-cache soundness rests on what `define-local!` does not bump [semantic]

`CtIR.Sym` and `CallSym` with a `CtRef.Free` cache an environment resolution
under a base frame and an epoch, where the base is the frame the body was
defined in: a closure's `defining-frame`, or a macro's. That key is sound only
because of three facts that must stay true together:

1. Lowering classifies every name bound by an enclosing `fn` or `let` as
   `CtRef.Name`, so a free name can never be shadowed by a local. Resolving one
   from the call frame and from the defining frame cannot differ.
2. `CtEnv.define-local!` (parameters, `let` values) deliberately does not
   advance the epoch, while `define!` and `add-import!` do.
3. Epoch stamps come from one process-wide counter, not a counter per store.
   Stores are copied (a warm session expands transient source against a copy of
   the snapshot), and two copies diverging from one base would otherwise reach
   the same per-store number with different bindings.

Break the first, by lowering a local as `Free` or by lowering a body in a
scope that does not list its binders, and a cached cell from one call answers
in another. Break the second the other way, by bumping on locals, and the
caches never hit. That fails quietly as lost speed, not as a wrong answer.

**Enforced by.** The expansion diff, the reference suite and the fixed point,
all of which a mis-scoped local breaks loudly. `CARP_DEBUG_CT` reports hit and
miss counts when the question is whether the caches work at all.

---

## Session bookkeeping

### 31. Overlay replay is per input [implementation]

`inputs` and `references` hold one slot per committed input. They are the
replay list, and a retained identity means something only for an input with
one definition. `definitions` and `dependencies` hold one slot per definition.
They are outputs of the replay and are never replayed. The name-keyed `upsert`
and `remove` refuse a definition owned by an input with several definitions
and point at `upsert-input` and `remove-input`. `upsert-input` replaces in
place: dropping the input and appending it would move it to the end of the
replay list and break dependents committed later.

**Enforced by.** `multi-definition-input-upsert-is-atomic?` in
`carp-session/test/carp-session.carp`.

### 32. Binding follows the latest committed definition of a name [semantic]

Replacing an overlay definition or shadowing a base binding rebinds the
committed dependents of that name, transitively, to the new definition. Commit
order does not change the final state. The mechanism is that replay order is
binding order, so a shadowing commit moves the inputs that own its dependents
after itself (`reordered-for-shadow`). Moved dependents drop their retained
identities on purpose: rebinding while keeping the old global identity
misresolves the reused replay. `upsert-input` detects shadowing after the
rebuild and replays once more in the new order. `remove` keeps its drop
semantics: removing a shadow drops the inputs of its dependents and restores
the base binding for new cells.

**Enforced by.** `base-shadow-is-commit-order-independent?` in the session
suite.

### 33. `emit-cell` copies the allocator; `infer-cell` does not [implementation]

`emit-cell` neither changes the session nor depends on what ran before it, and
its output is byte-identical for the same cell. Both rest on the copy. Making
it share the live allocator breaks
`emit-cell-is-deterministic-and-non-mutating?`. `infer-cell` advances the live
allocator, which uses up id space and does not affect emission.

---

## Bootstrap and Core loading

### 34. `add-c` and `relative-include` are redefined after Core loads [implementation]

In `load-with-core` in `driver-load.carp`: Core's `Dynamic.carp` defines
`add-c` through a `Project` `cmod` setting this compiler does not track. The
compiler's own definitions have to come after `(load "Core.carp")`, or Core's
version wins and programs that use `add-c` fail obscurely. Only construction
order and a comment enforce it.

### 35. The compiler prelude belongs to the callers that load Core, not to `compile-module-with` [implementation]

`ModuleLoader.with-compiler-prelude` adds generic `prefix` and `suffix`
definitions built on `slice`, which only Core provides. Adding them in the
pure entry points would break every compile without Core, including most of
the integration suite. `ModuleLoader.load` does not add them, and its own test
pins that the loader returns exactly the loaded forms. The callers are
`load-with-core` in `driver-load.carp` and the session's Core loader.

### 36. The list of Core files is written twice [accident]

`core-files` in `driver-load.carp` and `session-core-files` in
`carp-session/carp-core-loader.carp` hold the same list and are kept in sync
by hand. A difference is mostly loud ("module source not found"), because
inclusion is driven by the load directives in `Core.carp`. The quiet part is
the boot prelude drifting between the command line and the session. A change
to the files Core consists of has to touch both.

---

## Building the compiler itself

### 37. Never write a `let` with several body forms [semantic, about the reference compiler]

The reference compiler drops every `let` body form after the first, silently:

```clojure
(defn main [] (let [x 1] (IO.println "first") (IO.println "second")))
```

prints only `first`. This compiler runs them all. Code in `bootstrap.carp`'s
load graph that relies on a second body form therefore behaves differently in
a compiler built through the reference and in one built by itself. Use
`let-do`. The fixed point is the gate.
