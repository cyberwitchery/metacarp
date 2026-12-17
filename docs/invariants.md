# invariant and danger map

this is for maintainers. it is not an architecture overview. it lists the
cross-module contracts where a locally reasonable change breaks something far
away. entries name functions and tests, not line numbers.

each entry is tagged:

- **[semantic]**: a true invariant of the language or of compiler semantics. it
  cannot be designed away, only enforced better.
- **[implementation]**: a contract of the current design. a redesign could
  remove it, but until then it binds.
- **[accident]**: looks like an invariant and is residue. it is safe to change
  deliberately and dangerous to change accidentally.

---

## identity

### 1. expression ids survive every rewrite; synthesized nodes never collide with real ones [implementation]

**invariant.** every rewrite from `CoreExpr` through `SpecializedExpr` to
backend lowering copies the node's id. nodes synthesized after resolution use
`-1` or draw from an allocator seeded past the module's watermark:
`seed-backend-locals!` counts down from below the lowest real local, and
`*hoist-serial*` is raised above every specialized global id.

**participants.** carp-ir (`CoreIR.renumber`, `CoreIR.index-call-sites`,
`identify-generated`), carp-infer (node types keyed by owner and id),
carp-specialize (calls resolved by id), carp-ownership (`OwnershipAction`
sites, duplicate-id rejection per context), carp-backend (`ScopeDelete.site`,
match-temp naming), the source map (`backend-line-map` and `BackendLineMap`
lookups, keyed by id), carp-session provenance (`CoreProvenance.node-span`).

**why.** ids are the only cross-phase join key. types, spans, ownership
actions and line directives all attach by id. the ir carries none of them.

**failure mode.** a pass that clones a subtree without renumbering: ownership
rejects duplicates within a context, which is loud, but the source map and
session span lookups return the first match. the debugger points at the wrong
line, session reports carry the wrong span, and no gate fires. a pass that
renumbers real nodes detaches session identity reuse and `#line` mapping in the
same silent way.

**enforced by.** validation for globals only (`CoreIR.duplicate-global-id`, per
category), ownership's per-context uniqueness check, and otherwise convention.
`ScopeDelete.site` exists because a `set!`-site delete and a let-scope delete
on the same binder are different sites with one binder id.

**before changing, inspect.** `Ownership.prepare`'s id validation,
`cleanup-for`'s matching on binder and site, `backend-line-map`,
`Resolve.module-with-provenance-against-reusing`, `identify-generated`.

### 2. id ranges must never carry semantics [implementation]

**invariant.** no behavior may branch on the numeric range of an id.
provenance lives in explicit registries, such as
`DeriveContext.fallback-str-ids` in carp-derive.

**failure mode.** a range check ties correctness to the allocation strategy.
any allocator change then changes semantics between builds.

**enforced by.** convention only.

**before changing.** grep for comparisons against large integer literals near
id handling, and check `fallback-str-ids` and any new provenance registry.

### 3. cross-category id sharing is identity, not duplication [implementation]

**invariant.** a constructor declaration and its callable share one id on
purpose. `duplicate-global-id` checks per category only.

**failure mode.** making the validator check globally rejects every
constructor. extending id sharing to a new category without updating the
validator's category map disables the check there, silently.

**enforced by.** the carp-ir suite, which asserts cross-category sharing as
identity.

### 4. allocation order is part of the abi [implementation]

**invariant.** ids reach c symbol names: local names, hoist serials and
mangles. id allocation therefore has to be deterministic, and the
byte-identical fixed point of generations 2 and 3
(`scripts/check-fixed-point.sh`) is a determinism gate over the whole compiler.

**failure mode.** any nondeterministic iteration or allocation shows up as a
fixed-point failure. a change that perturbs an early id renames every
downstream symbol.

**enforced by.** the fixed point, on every commit and on two operating systems.

**before changing** any allocator: run `run-assurance.sh self`, not only the
phase suites.

---

## inference

### 5. merged inference results carry an empty substitution; every trace is normalized by the run that produced it [implementation]

**invariant.** an `InferredModule` handed to the back half
(`CarpCompiler.compile-inferred-module-with`) that was merged from several
inference runs contains no trace type that still needs a substitution. its
`substitution` field is empty by construction. `InferenceAnalysis.normalize`
and `InferenceAnalysis.append` in `carp-infer/analysis.carp` own this merge
boundary. `NormalizedAnalysis` has no substitution and is the only input
`append` accepts.

**why.** batch code in carp-specialize, and the
`SpecializeWork.normalized-node-types` memo, repair raw traces by applying
`InferredModule.substitution`. for a merged module that is empty, and
`Type.apply`'s fast path for an empty substitution makes the omission silent.

**failure mode.** traces that keep solver variables specialize fine until a
later commit makes a dormant polymorphic definition reachable. then they fail
with an unresolved-variable or non-concrete rejection, far from the mistake.

**enforced by.** the `NormalizedAnalysis` input type, the independent solver
space test in `carp-infer/test/analysis.carp`, and
`emits-after-committed-empty-map?` in `carp-session/test/core.carp`.

**before changing.** anything that caches or persists a trace type across a
merge boundary, `InferenceAnalysis.with-environment`, `session-analysis`, and
the `InferenceAnalysis.append-inferred` call in the session's `finish-overlay`.

`Infer.module-from-base` (see 10) is not a merge in this sense. it continues
the base's run: the solver starts from the base's substitution and the
variable counter from the base's next unused variable, so the traces of both
halves live in one variable space and the result's substitution extends the
base's. that is what lets it keep the base's traces raw. joining two runs that
each started at variable 0 is a merge, and goes through the path above.

### 6. the normalized-base memo is valid only because the base is immutable and `set-overlay!` is the only overlay mutation point [implementation]

**participants.** `CompilerSession.analysis` (a one-slot cache), `set-overlay!`
and `prepare-emit`.

**failure mode.** a feature that patches the base in place, or a second
overlay mutation path that skips `set-overlay!`, serves stale normalized
traces. that is the failure of entry 5 through a new door.

**enforced by.** convention and the docstrings.

**before changing.** every `Array.aset!` on `CompilerSession.overlay`.

### 7. the value restriction: only syntactic values generalize in lets [semantic]

**invariant.** `generalizable-value?` in carp-infer restricts let
generalization to literals, lambdas and references. application results get
monomorphic schemes.

**why.** without it, `(let [na (allocate n)] ...)` generalizes to
`forall a. (Array a)`, every use instantiates a fresh element variable, and
element sharing in a mutable array breaks.

**enforced by.** code, and the higher-order and `copy-map` fixtures. this is
standard hindley-milner and must not be simplified away.

### 8. recorded call types reflect solver state after the arguments unify [implementation]

**invariant.** the callee type recorded per `CallSite` is taken after the
solver bindings of the argument unifications apply (the `Type.solver-apply-at`
wrap in carp-infer's call case).

**failure mode.** specialization monomorphizes against a stale signature, a
closure's return type never propagates, and the error is "backend function
signature is not concrete", at a distance.

**enforced by.** code, and the higher-order and `copy-map` fixtures.

### 9. a signature on a deleter declares its type owned; the deleter of a generic type and derived copiers carry none [implementation]

**invariant.** `OwnershipClassify.facts-from-module` reads the signatures and
builtins of the `delete` implementations (`signature-arg0`) and records each
type they name as owned, a generic one for all its instances. `classify` asks
those keys first and then the fields: a declared type owns memory if one of its
fields does. `Derive.deletes` attaches a `CoreSignature (Fn [T] Unit)` to the
deleter of each concrete type. the deleter it derives for a generic type has
none, because whether an instance owns memory depends on its arguments. that
deleter takes each constructor apart and binds no field, ownership planning
deletes the owned fields in each specialization, and specialization makes the
instances on demand, so no instance needs a deleter of its own. `Derive.copies`
attaches none either: a generated signature would pin a concrete reference
lifetime that cannot unify with the lifetime variable of the `copy` interface.
the instance is pinned by a `(the (Ref T))`-style `Annotation` on the match
scrutinee instead.

**failure mode.** with a signature on the deleter of a generic type, every
instance classifies as owned, `(Pair Int Bool)` included. with a signature on
copiers, every generic copier fails with "cannot unify x with reference". a
type that owns memory its fields do not show, as `Box` does, depends on its
declared deleter's signature: without it the type classifies as unmanaged and
the program leaks with no diagnostic.

**enforced by.** `carp-llvm-backend/test/memory/generic-instance.carp` for
instances that only generic code makes. `derives-generic-deftype-copier?`,
`derives-generic-deftype-deleter?` and `deletes-generically-declared-owners?`
for the rest. the leak direction only trips the memory suites.

**before changing.** the sources `signature-arg0` reads (builtins and
signatures), `owns-through-fields?`, `Derive.generic-delete-keys`,
`infer-annotation`, and the `Annotation` case of `managed-renderable?` in the
backend.

### 10. the main inference builds on the one `close-generics` ran; that holds only while `close-generics` only adds [implementation]

`close-generics` infers the module to discover the generic instances it needs,
then adds per-instance copies and strs. it hands that inference back
(`Infer.module-resumable`, an `InferenceBase`) beside the module, and the
frontend (`infer-owned-base`) infers only the additions on top of it with
`Infer.module-from-base`. this is sound only while everything `close-generics`
returns that was in its input is unchanged: the same functions, values and
top-level expressions, with the same expression ids. the ids hold because its
`finish-indexing` renumbers owner-locally and its input is already numbered
that way (see 1), so renumbering again changes nothing. a pass added after
`close-generics`, or a change that makes it rewrite an existing definition,
breaks this silently: the main pass would keep types inferred for a body that
no longer exists.

one change is allowed and checked: an addition can take over a builtin's id
(`instance-copier!` replaces a generic `X.copy` builtin with a concrete
function under the same reference). code that refers to that builtin may then
infer differently, so when an existing definition, a top-level expression or
an overload candidate mentions a taken-over id, `module-from-base` infers the
whole module instead. a source-mapped build gets no base: `identify-generated`
renumbers generated nodes after `close-generics` inferred them.

**enforced by.** `infers-additions-on-a-base?` and
`reinfers-what-a-taken-over-builtin-changes?` in the infer suite, and
byte-identical self-compile output against a full second inference.

### 11. an overload choice is filtered again only when the solver has changed its type or a candidate's [implementation]

`settle-open-choices!` keeps a choice's fitting candidates
(`TypeChoice.filtered`) and skips filtering it again while
`Type.solver-changes?` says the solver has touched neither the choice's type
nor any kept candidate's (`candidates-unchanged?`). both matter: a candidate
inferred in the same recursive group as the call still has a placeholder type
when the choice is first filtered, so it fits anything, and binding the
placeholder later can make it stop fitting while the choice's own type stays
put. watching only the choice's type keeps such a candidate, and an overload
the reference resolves comes out ambiguous. a fit check that starts reading
anything else needs the skip widened to cover it.

**enforced by.** `overload-choice-refiltered-when-a-candidate-settles?` in the
integration suite.

---

## derivation, specialization and ownership

### 12. derive pass order is semantic: copies before deletes, strs before `close-generics` [implementation]

**invariant.** `derive-core-using` in carp-frontend runs typedefs, accessors,
pair-refs, copies, deletes, strs and `close-generics`, in that order.
`Derive.derive-target-keys` excludes types that already have a deleter, so
running deletes first suppresses copier generation. strs precede
`close-generics` so the generic fallback exists while per-instance strs win
dispatch.

**failure mode.** a reordering compiles clean. it produces shallow-aliasing
copies, which double-free once branch deletes fire, or generic `str` output
with no fields.

**enforced by.** construction order. the integration copier and deleter tests
catch the loud half.

**before changing.** the exclusion logic of `derive-target-keys`, and the
dispatch between the fallback `str` and the per-instance ones.

### 13. ownership reports; only the driver iterates [implementation]

**invariant.** `Ownership.prepare` never calls specialization. requirements
(`DeleteFunction[T]`, and copier and deleter demands for owned closure
captures) are data. the `specialize-closed-known` fixed point in
`metacarp.carp` is the only loop, and it terminates because requirement types
deduplicate by `CAbi.type-key` into a finite set.

**failure mode.** ownership calling into specialization brings back the phase
cycle the design exists to prevent. a requirement generator that mints a
different instance each round, which is anything not closed under the
substitution that discovered it, loops forever: there is no iteration cap and
no cycle detector. a non-regular recursive type does exactly that. with

```clojure
(deftype (Nest a) (Flat [a]) (Deep [(Box (Nest (Pair a a)))]))
```

and one use, the compiler does not terminate.

**enforced by.** the architecture, and `plans-delete-requirement?`,
`specializes-delete-on-demand?` and the managed-demand tests.

**before changing.** `SpecializationDemands`, `require-captures!`, the
deduplication by abi key, and the queue order of deleters, copiers and seeds.

### 14. every array of managed elements that reaches a delete site has its deep deleter demanded; the sentinel is for unmanaged elements only [implementation]

**invariant.** `CAbi.symbol-for-key` consults the selected module table first.
the `__carp_array_free` sentinel, a shallow `CARP_FREE(data)`, is used only on
a miss. this is sound because the ownership fixed point demands an
`ArrayDelete` instance for every array type with managed elements, so the
table always hits for those. the array templates ask
`OwnershipClassify.classify` whether the element owns memory, not whether a
`delete` implementation fits it: the deleter of a generic type fits every
instance, plain ones included.

**failure mode.** a miss for `(Array String)` frees the array shallowly and
every element leaks, with no diagnostic.

**enforced by.** `deep-deletes-managed-array-element-payloads?` in
`test/metacarp.carp`, which covers let-bound and hoisted sites.

**before changing.** the keying in `BackendSymbolSelection.for-module`,
`array-free-symbol`, and every use of the sentinel in both backends.

### 15. symbol tables key asymmetrically: deleters by argument type, copiers by return type [implementation]

`BackendSymbolSelection.for-module` keys deleters by the type key of the
argument and copiers by the type key of the return value, because `copy` takes
a reference and returns the owned value. making the two consistent empties one
table. everything still compiles, and closures stop deep-copying captures or
deletes stop resolving. the closure-capture and copier integration tests
enforce it. read both selection branches together.

### 16. a deleter declared once for every instance of a type is keyed generically [implementation]

`(sig delete (Fn [(Box a)] ()))` records the ownership fact under the key of
`(Box a)`, not of any instance, so `managed-mono?` asks `CAbi.generic-key` as
well as the instance key. without it `(Box Int)`, a heap cell no field accounts
for, classifies as unmanaged and nothing frees it. no gate on the compiler
catches that, because the leak is in the compiled program.

**enforced by.** `deletes-generically-declared-owners?` in the integration
suite.

### 17. a consuming move of a local that was already moved is rejected [semantic]

`state-mark-moved-checked` in carp-ownership flags a second consuming move of
an owned local, and the two-pass analysis of `while` puts a move carried
around a loop on the same check. both `(do (consume w) (consume w))` and
`(while (flip) (consume w))` are errors, as in the reference. the mark a `let`
makes when its scope ends uses the unchecked variant on purpose: a local dying
after it was consumed is the normal case.

**enforced by.** `rejects-sequential-move-after-move?` and
`rejects-loop-carried-move?` in `test/metacarp.carp`. the reference suite does
not cover this, because its use-after-move tests all use a reference after the
move.

### 18. a specialization context belongs to one fixed input [implementation]

`Specialize.prepare` builds a `SpecializeContext` from one core module and one
inferred module: the scheme index, the owner and call buckets over the
inference traces, and the implementations grouped by interface. nothing checks
that a later call passes the same pair, and no entry falls back to a scan when
they differ. a context used against a different core or inferred module (one
that a cell has since appended to, or another module entirely) answers
positions into arrays it was not built from, which the suites would show as a
wrong type or a wrong dispatch, not as a crash. a caller that keeps a context
across calls has to drop it whenever either input changes. the session drops
its cached one with the resident lowering views.

per-call state lives in `SpecializeWork`, made by each entry and released
before it returns: the indexed module solver, the normalized node-type slots,
the per-owner trace positions and the interface dispatch memo. the memo is
keyed by the interface id and an exact spelling of the call type, and the key
must tell apart every pair of types unification does. `Type.render` cannot
serve: it drops lifetimes and renames variables by order of appearance.

do not memoize `normalize-call` by `CallSite.id`. expression and call ids
repeat across owners, which is why the work record's trace positions are
rebuilt per owner, so an id-keyed memo returns one function's type for
another's call. the specialize suites catch it.

the worklist also records each new instance's dependencies, in instance
order, and materialization reads them back by position instead of calling
`dependencies-for` again. a new way to append an instance has to append its
dependencies too, or materialization pairs every later instance with the wrong
calls.

---

## primitive lowering

### 19. one lowering authority per primitive; a renderer arm must mean the same as the definition it bypasses [implementation]

**invariant.** call-site lowering knowledge lives in two places: the registry
(`PrimitiveLowering.ParameterizedTemplate` payloads, `template-c-for` source
templates, externals) and the id-keyed `cond` in the `GlobalCall` case of
`render-value-expression` in `carp-backend/carp-c-expressions.carp`. an arm
fires regardless of what the declaration table holds. adding an arm for a
primitive that has a template is therefore sound only if the arm means exactly
what calling the template means.

**failure mode.** an inline shallow `CARP_FREE` arm for `Array.delete`
overrides the deep template for the array field of every derived deleter.
there is no diagnostic. it shows only as leaked memory (see 14).

**enforced by.** nothing mechanical. partial guards are
`never-silently-defers-primitive-value-lowering?` and the codegen check in
`bench/nbody-codegen.sh`. treat the `cond` as a second registry.

**before adding or changing a primitive.** the ids the `cond` matches, the
names `template-c-for` knows in carp-primitives, and the `PrimitiveTemplate`
descriptors.

### 20. the dispatch for `length` is written twice and must stay identical [implementation]

the arm in `carp-c-expressions.carp` lowers `Array.length`,
`StaticArray.length` and the string and pattern lengths inline (`strlen` for
`String` and `Pattern`, `.len` otherwise, with variants behind a reference). the
`CollectionLength` template body in `carp-c-declarations.carp` mirrors it, and
says so in a comment. the template exists only for references in value
position, such as `&Array.length` passed to a higher-order function. call
sites always take the arm. editing one without the other makes value-position
and call-site lengths differ for `String` and `Pattern`, which is the failure of
entry 19 at a smaller scale. only the two comments enforce it.

### 21. arm-only primitives have prototypes and no bodies; using one as a value must keep being rejected [implementation]

`prototype` in `carp-c-declarations.carp` emits a declaration for plain
intrinsics, and nothing defines them. a reference to one in value position is
rejected in the backend today. if a change lets such a reference reach
emission, the result is a link error, which the suites that assert on emitted
strings cannot see. `never-silently-defers-primitive-value-lowering?` encodes
the rule: reject, or emit a definition. to make `&Array.unsafe-nth` work,
follow the `length` pattern (20), not an exemption.

---

## c names and layout

### 22. c type names and record layout are the reference's, because core writes them by hand [semantic]

core's own c templates name generated types and their members directly:
`Box.from-ptr` is `"Box__$a $NAME($a* p)"` with a body that writes `b.data`.
so the c name of a nominal application (`CAbi.nominal-name`: `Box__int`,
`Pair__int_String`, pointers mangled `_MUL_` in argument position) and the
layout of a record (flat, its own field names, no union and no tag) are abi,
not internal choices. a structural key that only has to be unique cannot
serve, because the templates were written against the reference's spelling.
sum types keep the tagged union (`data` and `tag`), which no template names.
the c and llvm layouts must agree here too: the llvm backend links its objects
against the same `deftemplate` c, and its single-variant struct `{ {fields} }`
matches the flat record because a one-member wrapper adds no padding.

**enforced by.** `parameterized-nominal-names-follow-the-reference?` in the
c-abi suite, `lays-records-out-flat?` in the integration suite, and the
reference suite itself: the reference's `test/box.carp` does not compile if
either diverges.

---

## resolution

### 23. resolve's per-resolution state resets in `module-inner`, not at the entries [implementation]

`*private-names*`, `*type-decl-stamp*`, `*type-decl-events*`,
`*resolve-stamp*`, `*local-binder-serial*` and the global-name index all
belong to one resolution. they reset in the preamble of `module-inner`, which
is the funnel all five public entries pass through: `module`,
`module-with-provenance`, `module-with-provenance-against`, `-against-reusing`
and `-seeded`. resetting at the entries instead leaves whichever one is added
or overlooked next reading the previous resolution's state.

`*local-binder-serial*` matters beyond resolution. local binder ids are built
from it and reach c symbol names, so a serial that outlived one resolution
would make the bytes emitted for a cell depend on what the process did before.
the cost of resetting is that locals from different resolution runs can share
ids. that is harmless downstream, where locals are scoped to a body, except
for `CoreProvenance.binding-span` joins across runs, which are keyed by id,
name and global and can pick the wrong span in a diagnostic.

**enforced by.** `cross-session-emits-are-deterministic?` in the session suite.
enforcement is narrow, and worth knowing before adding per-resolution state: a
cold process resolves exactly once, so the fixed point and the reference suite
cannot see stale state at all. the session tests in the phase suites are the
only gate that resolves twice in one process.

### 24. a definition shadows the binding its type derived; the derived binding still exists [semantic]

`(deftype (Box a) [data (Ptr a)])` derives `Box.init` from the field, and core
then defines a value-taking `Box.init` over it. the reference lets the later
definition win the name while the type keeps its constructor. here that is two
different lookups: `global-by-name` (the last of a name, so `derived-binding`
re-asserts the definition after the derived entry) and `constructor-binding`
(the constructor's own entry among the bindings the type declarations
produced), which is what a generated accessor or deleter body destructures
through and needs a scheme for. only a name the module defines shadows
(`*definition-names*`): a compiler-provided primitive of the same name, such as
`Pair.a`, is not a definition and must not take the name from the derived
accessor.

**enforced by.** `definition-shadows-the-derived-constructor?` in the resolve
suite.

---

## compile-time language

### 25. `ExpandConfig.init [@"Dynamic"]` is required at every driver that loads core [implementation]

the sites are the `ExpandConfig.init` calls in `driver.carp` and
`driver-llvm.carp`, and `Session.create` in carp-session. marking `Dynamic` a
prelude is what lets the helpers of quasiquote (`reduce`, `map`,
`collect-into`, which live in core's `List` and `Dynamic` modules) resolve bare
inside macro expansions. a new driver that forgets it fails with "unknown
binding `reduce`", only for macros that use a backtick, far from the omission.
`loads-real-core-gensym?` in `test/metacarp.carp` and the expand suites
enforce it for the existing drivers. a new driver has no guard until it copies
the configuration.

### 26. there are two compile-time file stacks, and they are not interchangeable [implementation]

`*ct-load-stack*` drives the meaning of `current-file` and `relative-to`
through the `Unsafe.load-stack` builtin. `*ct-step-files*` attributes trace
steps. both are in carp-ct-eval, and their docs say which is which. using one
for the other breaks relative loads inside macros from another file, or
attributes trace steps to the wrong file. the session's macro-provenance tests
(`macro-generated-errors-anchor-to-invocations?` and its neighbours) enforce
it.

### 27. compile-time dispatch order is the reference's: builtins beat definitions of the same name [semantic]

`apply-builtin` runs before environment lookup, in `run-call-values`, and a
macro bound to the same name still beats both. there is one call path, so the
rule holds in one place. carp-ct-infer keeps its own `builtin?` table, which
encodes the same rule by hand. reordering "to respect user definitions"
diverges from the reference's macro semantics. the expansion diff has a small
corpus and may not catch that. `carp-ct-infer/corpus/oracle.carp` would, and
no ci job runs it.

compile-time strings are indexed by unicode character, as in the reference's
`Commands.hs`, while runtime strings are indexed by byte. these asymmetries
are the reference's and are not ours to normalize.

### 28. transient expansion runs against a copy of the snapshot [implementation]

expanding against an `ExpandSnapshot` copies it and leaves it unchanged, so
compile-time `set!` effects and failures in transient source cannot change the
warm base. this one property is what makes every session query transactional.
`warm-cells-are-transactional-and-spanned?` and
`warm-expansion-queries-are-transactional?` enforce it. any new mutable
compile-time state threaded into expansion has to be added to the snapshot's
copy path, or those tests fail.

### 29. compile-time arithmetic is the reference's [semantic]

the evaluator mirrors the reference (`commandArith`, `commandDiv` and
`commandRound` in `Commands.hs`, `promoteNumber` in `Types.hs`): `CtNumber`
has an integral and a floating domain, with width promotion in the order `Byte`,
`Int`, `Long`, `Float`, `Double`. integral `/` is floor division, which core's dynamic
`imod` depends on. `round` rounds half to even and passes integral values
through at their width. there are no builtin arms for `mod`, `neg`, `inc` and
`dec`, so core's own dynamic definitions run. the surface printer renders
whole-number floats as `3.0f` and non-finite doubles as `Infinity`,
`-Infinity` and `NaN`, because compile-time `str` makes the spelling
observable.

**enforced by.** `test/expansion-corpus/numeric-promotion.carp` in the
expansion diff, and `expands-float-macro-arithmetic?` in the integration
suite.

### 30. inline-cache soundness rests on what `define-local!` does not bump [semantic]

`CtIR.Sym` and `CallSym` with a `CtRef.Free` cache an environment resolution
under a base frame and an epoch, where the base is the frame the body was
defined in: a closure's `defining-frame`, or a macro's. that key is sound only
because of three facts that must stay true together:

1. lowering classifies every name bound by an enclosing `fn` or `let` as
   `CtRef.Name`, so a free name can never be shadowed by a local. resolving one
   from the call frame and from the defining frame cannot differ.
2. `CtEnv.define-local!` (parameters, `let` values) deliberately does not
   advance the epoch, while `define!` and `add-import!` do.
3. epoch stamps come from one process-wide counter, not a counter per store.
   stores are copied (a warm session expands transient source against a copy of
   the snapshot), and two copies diverging from one base would otherwise reach
   the same per-store number with different bindings.

break the first, by lowering a local as `Free` or by lowering a body in a
scope that does not list its binders, and a cached cell from one call answers
in another. break the second the other way, by bumping on locals, and the
caches never hit. that fails quietly as lost speed, not as a wrong answer.

**enforced by.** the expansion diff, the reference suite and the fixed point,
all of which a mis-scoped local breaks loudly. `CARP_DEBUG_CT` reports hit and
miss counts when the question is whether the caches work at all.

---

## session bookkeeping

### 31. overlay replay is per input [implementation]

`inputs` and `references` hold one slot per committed input. they are the
replay list, and a retained identity means something only for an input with
one definition. `definitions` and `dependencies` hold one slot per definition.
they are outputs of the replay and are never replayed. the name-keyed `upsert`
and `remove` refuse a definition owned by an input with several definitions
and point at `upsert-input` and `remove-input`. `upsert-input` replaces in
place: dropping the input and appending it would move it to the end of the
replay list and break dependents committed later.

**enforced by.** `multi-definition-input-upsert-is-atomic?` in
`carp-session/test/carp-session.carp`.

### 32. binding follows the latest committed definition of a name [semantic]

replacing an overlay definition or shadowing a base binding rebinds the
committed dependents of that name, transitively, to the new definition. commit
order does not change the final state. the mechanism is that replay order is
binding order, so a shadowing commit moves the inputs that own its dependents
after itself (`reordered-for-shadow`). moved dependents drop their retained
identities on purpose: rebinding while keeping the old global identity
misresolves the reused replay. `upsert-input` detects shadowing after the
rebuild and replays once more in the new order. `remove` keeps its drop
semantics: removing a shadow drops the inputs of its dependents and restores
the base binding for new cells.

**enforced by.** `base-shadow-is-commit-order-independent?` in the session
suite.

### 33. `emit-cell` copies the allocator; `infer-cell` does not [implementation]

`emit-cell` neither changes the session nor depends on what ran before it, and
its output is byte-identical for the same cell. both rest on the copy. making
it share the live allocator breaks
`emit-cell-is-deterministic-and-non-mutating?`. `infer-cell` advances the live
allocator, which uses up id space and does not affect emission.

---

## bootstrap and core loading

### 34. `add-c` and `relative-include` are redefined after core loads [implementation]

in `load-with-core` in `driver-load.carp`: core's `Dynamic.carp` defines
`add-c` through a `Project` `cmod` setting this compiler does not track. the
compiler's own definitions have to come after `(load "Core.carp")`, or core's
version wins and programs that use `add-c` fail obscurely. only construction
order and a comment enforce it.

### 35. the compiler prelude belongs to the callers that load core, not to `compile-module-with` [implementation]

`ModuleLoader.with-compiler-prelude` adds generic `prefix` and `suffix`
definitions built on `slice`, which only core provides. adding them in the
pure entry points would break every compile without core, including most of
the integration suite. `ModuleLoader.load` does not add them, and its own test
pins that the loader returns exactly the loaded forms. the callers are
`load-with-core` in `driver-load.carp` and the session's core loader.

### 36. the list of core files is written twice [accident]

`core-files` in `driver-load.carp` and `session-core-files` in
`carp-session/carp-core-loader.carp` hold the same list and are kept in sync
by hand. a difference is mostly loud ("module source not found"), because
inclusion is driven by the load directives in `Core.carp`. the quiet part is
the boot prelude drifting between the command line and the session. a change
to the files core consists of has to touch both.

---

## building the compiler itself

### 37. never write a `let` with several body forms [semantic, about the reference compiler]

the reference compiler drops every `let` body form after the first, silently:

```clojure
(defn main [] (let [x 1] (IO.println "first") (IO.println "second")))
```

prints only `first`. this compiler runs them all. code in `bootstrap.carp`'s
load graph that relies on a second body form therefore behaves differently in
a compiler built through the reference and in one built by itself. use
`let-do`. the fixed point is the gate.
