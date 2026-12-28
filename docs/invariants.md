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
`-1` or a fresh id from `CoreIR.fresh-id!`, which no other node in the process
has.

**participants.** carp-ir (`CoreIR.fresh-id!`, `CoreIR.global-id`),
carp-infer (node types keyed by owner and id), carp-specialize (calls resolved
by id), carp-ownership (`OwnershipAction` sites, duplicate-id rejection per
context), carp-backend (`ScopeDelete.site`), the source map
(`backend-line-map` and `BackendLineMap` lookups, keyed by id), and program
provenance (`CoreProvenance.node-span`).

**why.** ids are the only cross-phase join key. types, spans, ownership
actions and line directives all attach by id. the ir carries none of them.

**failure mode.** a pass that clones a subtree without giving the clone fresh
ids: ownership rejects duplicates within a context, which is loud, but the
source map and span lookups return the first match. the debugger points at the
wrong line, editor features report the wrong span, and no gate fires. a pass
that gives real nodes new ids detaches them from their spans and their `#line`
mapping in the same silent way.

**enforced by.** validation for globals only (`CoreIR.duplicate-global-id`, per
category), ownership's per-context uniqueness check, and otherwise convention.
`ScopeDelete.site` exists because a `set!`-site delete and a let-scope delete
on the same binder are different sites with one binder id.

**before changing, inspect.** `Ownership.prepare`'s id validation,
`cleanup-for`'s matching on binder and site, `backend-line-map`,
`CoreIR.fresh-id!`.

### 2. id ranges must never carry semantics [implementation]

**invariant.** no behavior may branch on the numeric range of an id. provenance
is stored in explicit records: a `TypeRecord` holds the definitions derived for
its type, and a `DefinitionRecord` refers to the form it came from.

**failure mode.** a range check ties correctness to the allocation strategy.
any allocator change then changes semantics between builds, and ids depend on
what the process compiled before (see 4).

**enforced by.** convention only.

**before changing.** grep for comparisons against large integer literals near
id handling.

### 3. cross-category id sharing is identity, not duplication [implementation]

**invariant.** a constructor declaration and its callable share one id on
purpose. `duplicate-global-id` checks per category only.

**failure mode.** making the validator check globally rejects every
constructor. extending id sharing to a new category without updating the
validator's category map disables the check there, silently.

**enforced by.** the carp-ir suite, which asserts cross-category sharing as
identity.

### 4. emitted code does not depend on id values [implementation]

**invariant.** no c name is built from an id. ids are unique in the process, so
a program that an editor derives many times gets different ids each time. a
local is named by its carp name, with a counter per c function for repeated
names (`CBackend.local-symbol`). match temporaries are numbered per function.
the symbol of a lifted lambda is built from its owner's symbol, its position in
the owner and its type (`lifted-symbol`).

**failure mode.** a name built from an id makes the same program compile to
different c depending on what the process compiled before. a single batch
compile cannot show this, because it derives the program once.

**enforced by.** `the code of a cell does not depend on what was edited before`
in the session oracle and `cross-session-emits-are-deterministic?` in the
session suite. the byte-identical fixed point of generations 2 and 3
(`scripts/check-fixed-point.sh`) catches nondeterminism within one compile.

**before changing.** anything that renders an id into text that reaches c.

---

## inference

### 5. inference results are fully substituted before they are stored [implementation]

**invariant.** every type in an `InferredModule` is final: inference applies
its substitution before it returns, and the module carries no substitution. a
program combines types from different inference runs: `reinfer!` infers only
the definitions affected by an edit, against the schemes of the others, and the
records that were not inferred again keep the types from an earlier run.
`Program.inferred-module` joins them for lowering, and specialization uses them
as they are.

**failure mode.** a stored type that still contains a solver variable is read
by specialization as a variable of a different run. specialization then fails
with an unresolved-variable or non-concrete rejection, or unifies the variable
with an unrelated one that has the same number. this happens only in a program
that reached that state through edits.

**enforced by.** the type `InferredModule`, which has no substitution that
could be applied later, and the edit tests of the program and session suites,
which lower after partial inference.

**before changing.** anything in carp-infer that returns trace types before
the final solution is applied.

### 6. records are shared between versions of a program and immutable once shared [implementation]

`Program.with-inputs` reuses the inputs, forms, definitions, types and
instances that an edit does not affect by sharing their `Rc` records with the
previous version. several versions are alive at once: the language server's
base program and the program of each open file, or a session's program and the
candidate that a commit derives. a record may be mutated only while it is being
built, before it is wrapped in an `Rc`. a record taken from a program is copied
before it is changed (`expand-program` copies the old form records whose
declarations it collects again). mutating a shared record changes every version
that holds it, and the other versions then report types or diagnostics that
belong to a different edit.

**enforced by.** convention, and the session oracle, which compares an edited
session with one built fresh.

**before changing.** any setter called through `Rc.value-ref`.

### 7. the value restriction: only syntactic values generalize in lets [semantic]

**invariant.** `generalizable-value?` in carp-infer restricts let
generalization to literals, lambdas and references. application results get
monomorphic schemes.

**why.** without it, `(let [na (allocate n)] ...)` generalizes to
`forall a. (Array a)`, every use instantiates a fresh element variable, and
element sharing in a mutable array breaks.

**enforced by.** code, and the higher-order and `copy-map` fixtures. this is
standard hindley-milner and must not be simplified away.

### 8. top-level definitions are typed in dependency order; a value is typed by its body [semantic]

**invariant.** `Infer.infer-definitions` puts functions and values into one
dependency graph and infers it group by group. each group of mutually recursive
definitions is inferred together and generalized before the definitions that
refer to it. a value without a signature gets the generalized type of its body
(`generalize-local`), and each use instantiates it: `(def v (Maybe.Nothing))`
has the type `(Maybe a)` and can be used at `Int` and at `Bool`. specialization
creates one global for each type the value is used at, as the reference does.
if a use requires a type that the value's body rules out, the error is reported
at the use.

**why.** the reference behaves this way. if values were inferred after all
functions, every use of a value would share the value's type variable: a value
used at two types would be rejected, a misuse of `(def x 1)` would be reported
at `x` instead of at the use, and an edit to any definition that uses a value
would require inferring the value and all its other users again.

**enforced by.** the session meaning test "a value's type is its body's, and
each reader uses it at its own type", and the edit tests of the program suite.

**before changing.** the dependency graph and `infer-component` in carp-infer,
and how specialization names the instances of a value.

### 9. recorded call types reflect solver state after the arguments unify [implementation]

**invariant.** the callee type recorded per `CallSite` is taken after the
solver bindings of the argument unifications apply (the `Type.solver-apply-at`
wrap in carp-infer's call case).

**failure mode.** specialization monomorphizes against a stale signature, a
closure's return type never propagates, and the error is "backend function
signature is not concrete", at a distance.

**enforced by.** code, and the higher-order and `copy-map` fixtures.

### 10. a signature on a deleter declares its type owned; the deleter of a generic type carries none [implementation]

**invariant.** `OwnershipClassify.facts-from-module` reads the signatures and
builtins of the `delete` implementations (`signature-arg0`) and records each
type they name as owned, a generic one for all its instances. `classify` asks
those keys first and then the fields: a declared type owns memory if one of its
fields does. a deleter that the program writes can lack a signature too, and
`Resolve.assemble` gives it one before anything is derived
(`deleter-signatures`), so that it cannot be mistaken for the derived deleter of
a generic type. it does that for a function `T.delete` of one argument that an
`(implements delete T.delete)` names, if `T` is a declared type. a deleter with
another name, or without the `implements`, still needs its `sig`.
`derive-delete!` attaches a `CoreSignature (Fn [T] Unit)` to the deleter of each
concrete type. the deleter it derives for a generic type has none, because
whether an instance owns memory depends on its arguments. that deleter takes
each constructor apart and binds no field, ownership planning deletes the owned
fields in each specialization, and specialization creates the instances on
demand, so no instance needs a deleter of its own. the copy that `derive-copy!`
generates has the signature `(Fn [(Ref T)] T)` with an inferred lifetime. the
signature ties the copy to its type, and leaving the lifetime to inference
avoids a concrete lifetime that the lifetime variable of the `copy` interface
could not unify with.

**failure mode.** with a signature on the deleter of a generic type, every
instance classifies as owned, `(Pair Int Bool)` included. with a concrete
lifetime in a copy's signature, every copy fails with "cannot unify x with
reference". a
type that owns memory its fields do not show, as `Box` does, depends on its
declared deleter's signature: without it the type classifies as unmanaged and
the program leaks with no diagnostic.

**enforced by.** `carp-llvm-backend/test/memory/generic-instance.carp` for
instances that only generic code makes, and `unsigned-delete.carp` beside it for
deleters written without a signature. `derives-generic-deftype-copier?`,
`derives-generic-deftype-deleter?`, `deletes-generically-declared-owners?`,
`runs-deleters-without-a-signature?` and `leaves-functions-named-delete-alone?`
for the rest. the leak direction only trips the memory suites.

**before changing.** the sources `signature-arg0` reads (builtins and
signatures), `owns-through-fields?`, and the signatures `deleter-signatures`,
`derive-delete!` and `derive-copy!` attach.

### 11. a definition keeps its types only as long as everything its inference depended on is unchanged [implementation]

`annotation-of` reuses the types on every record if no definition was resolved
again and the program's declarations are unchanged (`declarations-key`: its
types, recursive types, constructors and includes). if the only definitions
that were resolved again or removed are functions, values and top-level
expressions, and none of the added or removed functions and values changes what
`Resolve.assemble` declares (`Resolve.declaring?`: the name of a primitive or
of a declared builtin, or a module function whose last segment is the name of
an interface), `reinfer!` infers a set of definitions together, against the
schemes of the others. the set starts with the definitions that were resolved
again and the definitions that refer to removed globals. it is then extended by
two rules until it stops growing:

1. a function or value in a recursive group with a member of the set is added,
   because inference types a group together: inferring one member against the
   generalized scheme of another would accept uses that the group as a whole
   rejects.
2. a definition that refers to a global in the set whose scheme changed is
   added.

the program keeps its declarations, updated with the overload sets that its
definitions now resolve to, and its types. the definitions that refer to a
global are found through each record's `references` and through the bodies of
the derived functions; a reference to an overload set counts as a reference to
each candidate. in every other case the whole program is inferred.

errors from validation, derivation and inference that belong to no definition
(`ProgramAnnotation.findings`: an invalid type, an error in a derived function)
are stored with the types, because they depend on the same things. a finding
refers to the global it concerns and is reported at that global's definition in
the version that reports it. `reinfer!` cannot tell whether such an error still
applies, so it does not handle a program in which inference has reported one,
either before the round or during it.

**failure mode.** if a scheme change is accepted without inferring the users of
the global again, their call types, and with them their instances, keep the old
type. a group member inferred on its own gets a type that inferring the group
would not give it. specialization then fails or picks the wrong implementation,
and only in a program that reached this state through edits.

a finding that is only reported through the diagnostics of one version
disappears after the next edit that reuses the types, although the error is
still present.

**enforced by.** the edit tests of the program suite and the session oracle,
which compare edited programs with programs built fresh from the same inputs.

**before changing.** what `declarations-key` covers, what `Resolve.assemble`
reads from functions, the order in which carp-infer types definitions (see
invariant 8), and the closure in `reinfer!`.

### 12. an overload choice is filtered again only when the solver has changed its type or a candidate's [implementation]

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

### 13. deriving one type reads the whole program [implementation]

**invariant.** `Derive.type-definitions` derives one type at a time, but the
result depends on `DeriveFacts`, which are collected from the whole module:
which types own memory (through their fields, transitively), which have a
deleter defined by the program, which of `T.copy`, `T.str` and similar
functions the program defines, and its builtins. a type whose constructors are
unchanged can therefore need different derived functions after another type or
a definition changes. the program derives every type whenever it infers the
whole program, and reuses derived definitions only on the paths of 11 that
cannot change any of these facts.

**failure mode.** reusing the derived definitions of a type because its own
constructors are unchanged keeps a shallow copy for a type one of whose fields
now owns memory, which leads to a double free once branch deletes run, or keeps
a derived `str` alongside one that the program now defines.

**enforced by.** the session oracle, and the derivation tests of the
integration suite.

**before changing.** `Derive.facts`, and which paths of 11 reuse
`Program.types`.

### 14. ownership reports; only the driver iterates [implementation]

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

### 15. every array of managed elements that reaches a delete site has its deep deleter demanded; the sentinel is for unmanaged elements only [implementation]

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

### 16. symbol tables key asymmetrically: deleters by argument type, copiers by return type [implementation]

`BackendSymbolSelection.for-module` keys deleters by the type key of the
argument and copiers by the type key of the return value, because `copy` takes
a reference and returns the owned value. making the two consistent empties one
table. everything still compiles, and closures stop deep-copying captures or
deletes stop resolving. the closure-capture and copier integration tests
enforce it. read both selection branches together.

### 17. a deleter declared once for every instance of a type is keyed generically [implementation]

`(sig delete (Fn [(Box a)] ()))` records the ownership fact under the key of
`(Box a)`, not of any instance, so `OwnershipClassify.classify` asks
`CAbi.generic-key` as well as the instance key. without it `(Box Int)`, a heap cell no field accounts
for, classifies as unmanaged and nothing frees it. no gate on the compiler
catches that, because the leak is in the compiled program.

**enforced by.** `deletes-generically-declared-owners?` in the integration
suite.

### 18. a consuming move of a local that was already moved is rejected [semantic]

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

### 19. a specialization context belongs to one fixed input [implementation]

`Specialize.prepare` builds a `SpecializeContext` from one core module and one
inferred module: the scheme index, the owner and call buckets over the
inference traces, and the implementations grouped by interface. nothing checks
that a later call passes the same pair, and no entry falls back to a scan when
they differ. a context used against a different core or inferred module (one
that a cell has since appended to, or another module entirely) answers
positions into arrays it was not built from, which the suites would show as a
wrong type or a wrong dispatch, not as a crash. a caller that keeps a context
across calls has to drop it whenever either input changes.
`Program.with-instances` and the session's ownership query each build a context
for the module they specialize and discard it afterwards.

per-call state lives in `SpecializeWork`, made by each entry and released
before it returns: the instance buckets, the trace positions of the owner being
specialized and the interface dispatch memo. the memo is keyed by the interface
id and an exact spelling of the call type, and the key must tell apart every
pair of types unification does. `Type.render` cannot serve: it drops lifetimes
and renames variables by order of appearance.

do not memoize `concrete-call`, or anything else that depends on the type of a
call, by `CallSite.id`. ids do not repeat across definitions, but the instances
of one definition share the ids of its calls, and `dependencies-for` gives each
instance's calls their own types. the calls that specialization makes itself,
such as those of `copy-callsite`, all have the id -1. so an id-keyed memo
returns one instance's type for another's call, and the instance calls the
wrong implementation without an error. the trace positions can be keyed by id
because they hold no types: `expression-type-for` applies the instance's
substitution at each lookup. `interface-calls-of-instances` in
`carp-specialize/test/carp-specialize.carp` and
`copies-every-instance-of-a-generic-sum?` in `test/metacarp.carp` catch such a
memo.

the worklist also records each new instance's dependencies, in instance order,
and materialization reads them back by position instead of calling
`dependencies-for` again. a new way to append an instance has to append its
dependencies too, or materialization pairs every later instance with the wrong
calls. it also records the instance that each demand comes from, in `owners`,
at the same index as the demand in the queue. if a demand fails, its owner gets
no body, and specialization continues with the next demand.

### 20. an instance is reused as long as its definition and the dispatch key are unchanged; missing instances are specialized over part of the program [implementation]

**invariant.** `Program.with-instances` reuses an `InstanceRecord` as long as
the program still holds the definition record it was specialized from and the
dispatch key is the same (`dispatch-key`: the implementations and overloads
that specialization chooses from). it specializes only the roots without an
instance and the instances that a reused instance needs and that do not exist,
in rounds. each round specializes a module that contains the requested bodies
and only declarations for everything else (`part-of`). a use of a definition
that the module does not contain gets an instance without a body and is
returned as a demand for the next round (`Specialize.part-with-context`). the
instance of a builtin is recorded together with the instances its
implementation needs, so that instances reachable only through a builtin are
reused as well. an instance that cannot be specialized gets no record, so the
next check requests it and reports the error again.

**failure mode.** an instance that is reused after dispatch changed calls an
implementation that the program no longer selects. a part that lacks a scheme
or an implementation that its bodies refer to fails with a missing definition
on code that a build accepts. if the instances reachable only through builtins
are not recorded, they are specialized again on every check.

**enforced by.** `carp-program/test/instances.carp`, and the error recovery
tests in `carp-program/test/analysis.carp`.

**before changing.** `part-of`, `dispatch-key`, `still-held?` and `reached`.

### 21. after `RefLift`, evaluating an argument of a call does nothing [semantic]

**invariant.** each argument of a call and each element of a literal is a
literal, a variable, a borrow of a variable, or a `deref` of one of these
(`RefLift.atomic?`). everything else is bound to a `_reflift` temporary before
the call, in the order it is written. a pass after `RefLift` must not put an
expression with an effect back into an argument. a `deref` must not be bound:
its value belongs to what it is read from, and a temporary would be deleted.

**failure mode.** the c compiler chooses the order of the arguments, so the c and
llvm backends print different things. a c macro runs an argument twice, or does
not compile because it needs an lvalue. a bound `deref` of a closure or a string
is freed twice.

**enforced by.** `carp-llvm-backend/test/memory/argument-order.carp` under both
backends, and `test_a_c_macro_gets_each_argument_once_and_as_an_lvalue` in
`test/cli.py`.

**before changing.** `RefLift.extract-operand`, and `hoist-node` in the backend.

### 22. a delete moves to the last use of a value only if everything that can hold a borrow of it is known [semantic]

**invariant.** `Ownership.holders-of` walks the values bound in the `let` chain
after the binder. a binding joins the holders if its value mentions one and its
type can hold a borrow, and the delete goes after the last mention of any holder.
the delete stays at the end of the scope if a value that mentions a holder can
store a borrow elsewhere: with a `set!`, with a call that is given a reference to
something that can hold one, or as a raw pointer. a type registered without
fields can hold anything. a `Ptr` in a type of indirections with a deleter, such
as `Box`, is memory the type owns.

**failure mode.** if a holder is missed, the value is freed while something still
reads it. nothing is reported at compile time, and the program often prints the
right text anyway, because freed memory keeps its content until it is used
again. if too much counts as a holder, programs hold all their large values at
once, and no test of behaviour notices.

**enforced by.** `kept-borrow.carp` and `early-delete.carp` in
`carp-llvm-backend/test/memory`. the first allocates a value of the same size
before each read, and the second reads the memory balance inside the scope. the
sanitizer job covers these fixtures and the reference corpus.

**before changing.** `type-keeps-borrow-in?`, `stores-borrow?`, `holders-of` and
`insert-delete-at-last-use`. a no about a type is only remembered once the
outermost question is answered, because a type can contain itself.

---

## primitive lowering

### 23. one lowering authority per primitive; a renderer arm must mean the same as the definition it bypasses [implementation]

**invariant.** call-site lowering knowledge lives in two places: the registry
(`PrimitiveLowering.ParameterizedTemplate` payloads, `template-c-for` source
templates, externals) and the id-keyed `cond` in the `GlobalCall` case of
`render-value-expression` in `carp-backend/carp-c-expressions.carp`. an arm
fires regardless of what the declaration table holds. adding an arm for a
primitive that has a template is therefore sound only if the arm means exactly
what calling the template means.

**failure mode.** an inline shallow `CARP_FREE` arm for `Array.delete`
overrides the deep template for the array field of every derived deleter.
there is no diagnostic. it shows only as leaked memory (see 15).

**values that are replaced.** `StaticArray.aset!` and `field-set!` delete the
value they overwrite, but the ownership plan inserts no call for it.
`collect-into!` in carp-ownership only demands the deleter of its type. each
backend deletes the old value in its own arm, after the new one is evaluated,
because that can be made from the old one. an arm that only stores leaks the old
value, without a diagnostic. the uninitialized setters have no old value.
`static-array-set.carp` and `field-set.carp` in `carp-llvm-backend/test/memory`
check this with both backends.

**elements without storage.** `()` and a reference to it have no c value
(`CAbi.storage-free?`), so a primitive on an array of them must not read, write
or pass on an element. the operands still run, the length still changes, and an
element takes one byte of the buffer, as `sizeof(void)` does in gnu c, so
allocations and memory manifests are those of any other array. no c template has
a parameter for such an argument: `append-parameters!` and
`elide-template-parameters` leave it out, as calls do. the rest is decided in
each place: `render-element-store` for literals, `*element-primitives*` for the
`cond`, `storage-free-body-for` for the templates of `template-c-for`, and the
arms of `template-definition` for `PrimitiveTemplate`. only the array itself
decides. the element that is added to an `(Array (Array ()))` is an array of
`()` too, but it has storage.

a reference to an element without storage is not always without storage itself.
`&()` is, but `&&()`, which `unsafe-nth` returns for an array of `&()`, is a
pointer that callers pass on. each place that makes one has to give it a value:
`unsafe-nth` the address of the element's byte, and `ref` and a `match-ref`
binder null, in both backends.

the body of a template can name a parameter that is left out, as core's
`Box.init` does, and then it needs a value for it. `unit-value-body` turns such
a body into a function of its own, in which `()` is an empty struct, and the
template calls this function. clang passes an empty struct in no register on
linux, macos and wasm, so the body can also call a function pointer that has no
parameter for it. all other bodies keep `void`. core steps through a `(Ptr ())`
byte by byte and takes the size of what it points to, and an empty struct has
size 0.

**enforced by.** nothing mechanical. partial guards are
`never-silently-defers-primitive-value-lowering?` and the codegen check in
`bench/nbody-codegen.sh`. treat the `cond` as a second registry. for elements
without storage, `unit-elements.carp` in `carp-llvm-backend/test/memory` runs
the primitives with both backends, `nested-unit-reference.carp` next to it
passes on references to `&()`, and `unit-box.carp` runs templates whose body
names a parameter that is left out.

**before adding or changing a primitive.** the ids the `cond` matches, the
names `template-c-for` and `storage-free-body-for` know in carp-primitives, and
the `PrimitiveTemplate` descriptors.

### 24. the dispatch for `length` is written twice and must stay identical [implementation]

the arm in `carp-c-expressions.carp` lowers `Array.length`,
`StaticArray.length` and the string and pattern lengths inline (`strlen` for
`String` and `Pattern`, `.len` otherwise, with variants behind a reference). the
`CollectionLength` template body in `carp-c-declarations.carp` mirrors it, and
says so in a comment. the template exists only for references in value
position, such as `&Array.length` passed to a higher-order function. call
sites always take the arm. editing one without the other makes value-position
and call-site lengths differ for `String` and `Pattern`, which is the failure of
entry 23 at a smaller scale. only the two comments enforce it.

### 25. arm-only primitives have prototypes and no bodies; nothing may refer to their symbols [implementation]

**invariant.** `prototype` in `carp-c-declarations.carp` emits a declaration
for plain intrinsics, and nothing defines them. `PrimitiveRegistry.bodiless?`
says which primitives these are. every use of one is compiled inline, wrapped
or rejected:

- a call has an arm in both backends. where no arm fits, the backend reports
  an error instead of calling the symbol.
- a value is wrapped by specialization in a function that calls the primitive,
  if the primitive is one of `PrimitiveRegistry.*inlined-functions*`
  (`inlined-function-value`).
- any other value, such as `deref`, is an error of specialization.

**failure mode.** a reference that reaches emission is a link error, or a
symbol the jit does not find. the suites that assert on emitted strings cannot
see either.

**enforced by.** `never-silently-defers-primitive-value-lowering?`,
`rejects-special-form-as-a-value?` and
`rejects-call-of-builtin-without-body?` in the integration suite,
`undeclared-root-names` in the carp-primitives suite, and `bare-names.carp`
among the memory fixtures, which links and runs under both backends.

**before adding a primitive.** give it a template, or an arm in both backends.
if a program can use it as a function, an arm alone is not enough: add its name
to `*inlined-functions*`. name a member of a module with its module only. a
registry name is a top-level global of every program, and it wins over the
members of all modules, so a bare `unsafe-nth` there hides
`StaticArray.unsafe-nth` from code that leaves the module out, under an id that
no arm knows.

---

## c names and layout

### 26. c type names and record layout are the reference's, because core writes them by hand [semantic]

core's own c templates name generated types and their members directly:
`Box.from-ptr` is `"Box__$a $NAME($a* p)"` with a body that writes `b.data`.
so the c name of a nominal application (`CAbi.nominal-name`: `Box__int`,
`Pair__int_String`, pointers mangled `_MUL_` in argument position) and the
layout of a record (flat, its own field names, no union and no tag) are abi,
not internal choices. a structural key that only has to be unique cannot
serve, because the templates were written against the reference's spelling.
a type variable in a template is therefore replaced by position
(`replace-template-type`): in `Box__$a` it continues an identifier and is
spelled as in a name, so a box of an `(Array Int)` is `Box__Array__int`, and in
`$a* p` it is the c type, `Array`.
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

### 27. resolution's per-definition records are reset for each definition, and its tables for each collection [implementation]

`Resolve.begin-definition!` clears the per-definition records: the lookups,
scopes, uses, mentions, type names and type regions, which the program stores
on the definition's record right after resolving it. `collect-constructors`
clears the records it makes for the whole program: the types that type
declarations name, the declared types, and the field, case or type name that
each derived function comes from. `Resolve.declare` resets the state for the
declarations of one form (`*private-names*`, `*definition-names*`,
`*type-decl-stamp*`, `*type-decl-events*`), and `finish-declarations!` sets the
program-wide tables that resolution reads. `module-inner`, used by the entry
points that resolve a whole module at once, collects through `collect-program`
in the same way. if any of these resets is missing, the records of one
definition leak into the next. that shows up as wrong hover and completion
results, not as a compile error.

local binder ids come from `CoreIR.fresh-id!`, so binders from different
resolutions never share an id, and they never reach c names (see 4).

**enforced by.** the query suite of carp-program, which checks the records of
each definition.

### 28. a definition shadows the binding its type derived; the derived binding still exists [semantic]

`(deftype (Box a) [data (Ptr a)])` derives `Box.init` from the field, and core
then defines a value-taking `Box.init` over it. the reference lets the later
definition win the name while the type keeps its constructor. here that is two
different lookups: `global-by-name` (the last of a name, so `derived-binding!`
re-asserts the definition after the derived entry) and `constructor-binding`
(the constructor's own entry among the bindings the type declarations
produced), which is what a generated accessor or deleter body destructures
through and needs a scheme for. only a name the module defines shadows
(`*definition-names*`): a compiler-provided primitive of the same name, such as
`Pair.a`, is not a definition and must not take the name from the derived
accessor.

**enforced by.** `definition-shadows-the-derived-constructor?` in the resolve
suite.

### 29. a member belongs to the longest declared type that its name starts with [semantic]

a type that is declared more than once has generations, and every name under
the type resolves to the generation that is live at the place of the reference:
`generation-qualify` rewrites the type in a dotted name, and
`live-generation-member?` drops candidates of other generations. the type a
name belongs to is the longest declared type name that is a prefix of it
(`member-owner`), so `JSON.ParseError.init` belongs to `JSON.ParseError`, not
to `JSON`. a type declared inside the module of another type has generations of
its own, and the definitions derived from it are named after it alone
(`event-generation-name`).

**failure mode.** if the enclosing type were rewritten instead, declaring
`JSON` again would make the constructor of `JSON.ParseError` impossible to
find, and the program would fail with "missing nominal constructor reference"
at a declaration that did not change. a session runs into this when a cell
declares a type again that a loaded file already declares.

**enforced by.** `nested-type-outlives-its-module-type?` and
`nested-type-is-redefined-with-its-module-type?` in the resolve suite, and `a
second input declares a type and the type in its module again` in
`carp-program/test/editing.carp`.

---

## compile-time language

### 30. `ExpandConfig.init [@"Dynamic"]` is required at every driver that loads core [implementation]

the sites are the `ExpandConfig.init` calls in `load-program` in
`driver-load.carp`, which both drivers use, `Session.create` in carp-session,
`ReplPrelude.create-session` in carp-repl and `LspServer.serve` in carp-lsp.
marking `Dynamic` a prelude is what lets the helpers of quasiquote (`reduce`,
`map`, `collect-into`, which live in core's `List` and `Dynamic` modules)
resolve bare inside macro expansions. a new driver that forgets it fails with
"unknown binding `reduce`", only for macros that use a backtick, far from the
omission. `loads-real-core-gensym?` in `test/metacarp.carp` and the expand
suites enforce it for the existing drivers. a new driver has no guard until it
copies the configuration.

### 31. there are two compile-time file stacks, and they are not interchangeable [implementation]

`*ct-load-stack*` drives the meaning of `current-file` and `relative-to`
through the `Unsafe.load-stack` builtin. `*ct-step-files*` attributes trace
steps. both are in carp-ct-eval, and their docs say which is which. using one
for the other breaks relative loads inside macros from another file, or
attributes trace steps to the wrong file. the session's macro-provenance tests
(`macro-generated-errors-anchor-to-invocations?` and its neighbours) enforce
it.

### 32. compile-time dispatch order is the reference's: builtins beat definitions of the same name [semantic]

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

### 33. transient expansion runs against a copy of the snapshot [implementation]

expanding against an `ExpandSnapshot` copies it and leaves it unchanged, so
compile-time `set!` effects and failures in transient source cannot change the
warm base. this one property is what makes every session query transactional.
`warm-cells-are-transactional-and-spanned?` and
`warm-expansion-queries-are-transactional?` enforce it. any new mutable
compile-time state threaded into expansion has to be added to the snapshot's
copy path, or those tests fail.

compiled compile-time code is shared between copies, not copied: closures and
macros hold it through `Rc`. its only mutable state is its inline caches, and a
cache entry is valid only for the frame and environment epoch it was filled for
(see 35).

### 34. compile-time arithmetic is the reference's [semantic]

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

### 35. inline-cache soundness rests on what `define-local!` does not bump [semantic]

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

### 36. a unit is a top-level form, or one form in the body of a `(defmodule Name ...)` [implementation]

`Program` splits each input into units (`InputUnit`). a unit is a top-level
form. a `(defmodule Name ...)` form is split, recursively, into an opening
unit, one unit per form of its body, and a closing unit. the expander keeps the
modules open between units (`ExpandEnvironment.open`) and wraps the expansion
of a body form in a `defmodule` for each open module, so declaration and
resolution see ordinary top-level forms. the opening unit contains only
`(defmodule Name)`, so an edit in the body does not change it or the module's
frame. the closing unit contains the whole module and binds its source
(`__sexpr_`). a module generated by a macro stays one unit. if the opening unit
contained the whole module, every edit to a member would create the module's
frame again, and every member that writes into the frame would have to be
expanded again as well.

**enforced by.** `editing one member of a module changes that member only` and
`a signature an edit leaves as it was stays the record it was` in
`carp-program/test/editing.carp`; the reference suite, whose outputs and
inferred types are the same with and without units.

### 37. the spans in a record refer to the text as it was when the record was created [implementation]

`FormRecord.anchor` is the byte offset at which the form started when its
records were created, and `Program.shifts` holds how far each form has moved
since. every span stored in a form record or a definition record refers to the
text as it was then. everything the program returns is shifted by the form's
shift: diagnostics (`Program.placed-diagnostic`), `Program.provenance` and
`record-provenance`, every query in `ProgramQuery`, and the session's reports.
the span of a global belongs to the form of the record with the global's id
(`Program.owner-of`). an instance stores its errors with the same span base as
the record it was specialized from, so `body-record` creates them with the
record's own spans, and they are shifted when they are read. code that uses the
spans of a record directly reports stale positions once an edit above the form
moves it.

two things recorded while preparing the type declarations belong to no record:
the span of a constructor, and the error for a member type that does not
resolve. `declare-forms!` therefore adds the type declarations of a moved form
with their current spans (`Resolve.add-declarations!`, `Surface.move!`), so
that preparation works with current positions. only byte offsets are shifted,
as everywhere in a program; lines and columns are computed from the text.

**enforced by.** `a definition an edit above it moves reports where it is now`,
`a name in a moved definition is found where it is now`, the module variant and
`what is reported about a type is reported where an edit moves it` in
`carp-program/test/editing.carp`.

### 38. a unit is replayed from its journal only if nothing it read has changed [implementation]

`MacroExpand.expand-unit!` records the reads and changes of a unit's expansion
in an `ExpandJournal`. the reads are the names looked up and the cells read
(`CtEnv.begin-reads!`, in `lookup-status`, `local-cell` and `shared-cell`), the
macros, modules, metadata, project settings and typing forms read
(`CtEnv.read-key!`, in `macro-by-name`, the two `module-frame`s, `meta-value`,
`recorded-config` and `special-type`), and the scope the unit was expanded in.
the changes are those to the store (`CtEnv.collect-effect!`) and to the
append-only tables. `expand-program` replays a later unit from its journal
(`replay!`) unless `stale?` finds that the unit read something that was changed
by a unit that was expanded again, removed or reordered. every read the
compile-time language can make has to go through one of the functions above. a
read that does not is not recorded, and a unit that made it is replayed with a
stale result. a change that has no key, such as an import or a prelude, is
recorded as a write of `*`, which makes every later unit stale. a snapshot of
the environment is kept before a unit when expanding the units since the last
snapshot again would cost about as much as keeping it (`MacroExpand.weight`). a
snapshot taken before a unit that did not change remains valid and is kept.

**enforced by.** `carp-expand/test/journal.carp`, `carp-ct-env/test` (effects
and reads), and in `carp-program/test/editing.carp`: `an edit expands no later
form that read nothing it changed`, and the macro, dynamic value and removal
cases next to it.

### 39. the gensym counter is not recorded as a read or a change [semantic]

core's `gensym-with` reads and writes `*gensym-counter*`, so by the rules of 38
every macro that generates a name would depend on every macro expanded before
it. the expander therefore treats the counter like the id allocator: each unit
starts from the highest value the counter has had in the process
(`*expand-names-issued*`), and the unit's reads and writes of the counter are
not recorded in its journal. generated names never repeat within a process, and
their numbers carry no other meaning: a batch compile produces the same numbers
every time, but an edited program gets different numbers than the same program
built fresh. this applies only to `*gensym-counter*`. a counter that a program
defines itself is ordinary state and follows the inputs in order.

**enforced by.** `generated names differ only in their numbers` and `a
compile-time counter follows the inputs in order` in the session oracle; the
fixed point.

### 40. a journal can only be replayed on an environment derived from the one it was recorded in [implementation]

an effect refers to frames and cells by id, so it can only be applied to a
store that contains them. every expansion of a program starts from
`Program.origin`, the environment created once in `Program.empty`, or from a
snapshot taken later. a fresh `MacroExpand.environment` has a different root
frame, and replaying a journal on it would append to frames that it does not
have.

**enforced by.** `carp-expand/test/journal.carp`, which replays onto a
snapshot taken before the units ran.

---

## session bookkeeping

### 41. a session's inputs are its program's inputs, in commit order [implementation]

`CompilerSession.inputs` holds the committed inputs after the base. every
commit builds the candidate list of inputs (`put-in-place` keeps a replaced
input at its position), derives the program for it with `Program.with-inputs`,
and adopts both only if the candidate program has no new diagnostic
(`commit!`). `upsert` and `remove`, which work by name, apply to an input that
contains one definition and reject an input with several. replacing an input at
its position matters: removing it and appending the new one would move it
behind the inputs that depend on it.

**enforced by.** `multi-definition-input-upsert-is-atomic?` in the session
suite and `refused commits leave nothing` in the oracle.

### 42. a name refers to its latest definition [semantic]

a program binds a name to its last declaration, regardless of kind: a later
function or value replaces an earlier one (`add-function!`, `add-value!`,
`drop-value!`, `drop-function!`), and a declaration in the program replaces a
primitive builtin of the same name (`undeclared-primitives`). because a
session's inputs are its program's inputs in order, a definition committed
later rebinds every use of its name, including uses in earlier inputs, and
removing it makes those uses refer to the previous definition again.

**enforced by.** `a name defined by two inputs follows the inputs` and `a
replaced use gives what its inputs give` in the oracle, and `a primitive
builtin the program declares again is replaced` in the resolver suite.

### 43. queries derive a program and discard it [implementation]

`infer-cell`, `emit-cell`, the `lower-cell` entry points and `analysis` derive
the session's program with the cell added and never store it. only `commit!`
replaces the program of a session. if a query stored its program, or kept part
of it, a later commit could see a cell that was never committed.

**enforced by.** `emit-cell-is-deterministic-and-non-mutating?` and
`warm-cells-are-transactional-and-spanned?` in the session suite.

---

## bootstrap and core loading

### 44. `add-c` and `relative-include` are redefined after core loads [implementation]

in `boot-text` in `driver-load.carp`: core's `Dynamic.carp` defines
`add-c` through a `Project` `cmod` setting this compiler does not track. the
compiler's own definitions have to come after `(load "Core.carp")`, or core's
version wins and programs that use `add-c` fail obscurely. only construction
order and a comment enforce it.

### 45. the compiler prelude is an input of programs that load core [implementation]

`boot-inputs` in `driver-load.carp` adds `ModuleLoader.compiler-prelude-text`
(generic `prefix` and `suffix` built on core's `slice`) after the boot text,
unless the program has no core. the prelude uses core, so adding it to a
program without core would break that compile, and with it most of the
integration suite. the batch compiler and `Session.create` both start from
`boot-inputs`. `ModuleLoader.with-compiler-prelude` adds the same forms to a
module that a test builds by hand.

### 46. core is read through its own loads [implementation]

a program that loads core reads `Core.carp` and follows its `load` forms
through the loader callback (`load-target`, `resolve-load-target`), so the set
of core files and their order come from `Core.carp` alone. the compiler has no
list of them. `carp-backend/test/execute-core.carp` has a list of its own, in
order to run core's files one at a time, and has to be updated by hand when
core's files change.

---

## building the compiler itself

### 47. never write a `let` with several body forms [semantic, about the reference compiler]

the reference compiler drops every `let` body form after the first, silently:

```clojure
(defn main [] (let [x 1] (IO.println "first") (IO.println "second")))
```

prints only `first`. this compiler runs them all. code in `bootstrap.carp`'s
load graph that relies on a second body form therefore behaves differently in
a compiler built through the reference and in one built by itself. use
`let-do`. the fixed point is the gate.

### 48. a `sig` before its definition can make the reference reject sound code [accident, about the reference compiler]

when a `sig` is placed before its `defn`, the reference's ownership check can
treat a borrow as depending on a value whose scope ends earlier, and reject
sound code. the same function without the `sig`, or with the `sig` after the
`defn`, compiles:

```clojure
(deftype P [value (Maybe (Box Int))])
(deftype Ren [seen (Array Int)])
(defn same-boxed? [l r ren] (do (Array.push-back! (Ren.seen ren) @l) (= @l @r)))
(sig same? (Fn [(Ref P) (Ref P)] Bool))
(defn same? [before after]
  (let-do [ren (Ren.init [])
           same true]
    (match-ref (P.value before)
      (Maybe.Just left)
        (match-ref (P.value after)
          (Maybe.Just right)
            (unless (same-boxed? (Box.peek left) (Box.peek right) &ren)
              (set! same false))
          (Maybe.Nothing) (set! same false))
      (Maybe.Nothing) ())
    (and same (Int.= 0 (Array.length (Ren.seen &ren))))))
```

the reference reports that "the reference `(Box.peek left)` is no longer
valid". in `bootstrap.carp`'s load graph, declare a function that is used
before its definition with `private` and `hidden` where possible, and use `sig`
only for functions whose type has to be stated. the reference build in CI is
the gate.

### 49. the reference can make a loop's borrow depend on a value created inside the loop [accident, about the reference compiler]

when the body of a loop over a collection creates a value and fills it, by
reference, from references into the collection, the reference's ownership check
can conclude that the borrow of the collection depends on the new value, and
reject the next iteration of the loop:

```clojure
(defn count-all []
  (let-do [records [[(Pair.init 1 @"a")]]
           total 0]
    (for [i 0 (Array.length &records)]
      (let-do [record (Array.unsafe-nth &records i)
               spans (the (Map Int String) (Map.create))]
        (for [j 0 (Array.length record)]
          (let [node (Array.unsafe-nth record j)]
            (Map.put! &spans (Pair.a node) (Pair.b node))))
        (set! total (+ total (Map.length &spans)))))
    total))
```

the reference reports that "the reference `(ref records)` is no longer valid
because the value it depends on (`spans`) has been moved or deleted". this
compiler accepts it. in `bootstrap.carp`'s load graph, fill the value in a
separate function that returns it, as `ProgramQuery.node-spans` does. the
reference build in CI is the gate.

### 50. a closure must not call the function it is written in [accident, about the reference compiler]

inside a closure, the reference takes the name of the enclosing function for the
closure itself, so a recursive call from the closure calls the closure:

```clojure
(deftype Tree [value Int children (Array (Box Tree))])
(defn has? [n tree]
  (if (= n @(Tree.value tree))
    true
    (Array.any? &(fn [child] (has? n (Box.peek child))) (Tree.children tree))))
```

the reference compiles this, and the program crashes, or runs forever if the
closure and the function take arguments of the same types. this compiler calls
`has?`. in `bootstrap.carp`'s load graph, put the recursive call in a loop or in
a function of its own. the `reference` job in CI is the gate, because it builds
`main.carp` with the compiler the reference built.

### 54. a `match` arm must not bind an owned value to a name that is in scope [accident, about the reference compiler]

if a pattern binds a value that has to be deleted, and a parameter or a `let`
around the `match` has the same name, the reference finds two owners for the
name:

```clojure
(defn text [n] (if (> n 0) (Maybe.Just @"a") (Maybe.Nothing)))
(defn f [name n]
  (match (text n)
    (Maybe.Just name) (String.append &name &name)
    (Maybe.Nothing) @name))
```

it stops with "Too many variables with the same name in set" and the place
where the inner name is used, not the place of the outer one. so a new parameter
can break an arm far below it. a `let` may shadow a name. this compiler accepts
both. in `bootstrap.carp`'s load graph, use another name, as
`CtEval.apply-builtin` does with `written`. the `reference` job in CI is the
gate.

## cell builds

### 51. a variable of a c header exists once in a built cell [semantic]

`CellBuilder` puts the functions of the runtime headers into an object file that
every cell links with, while clang still defines the headers' global variables
in the cell as well. so `compile-headers` marks each global variable weak, and
does not split headers that have a `static` variable that can change: the cell
and the object file would each have a copy, and a program would read one after
writing the other. nothing fails when that happens, the cell only prints a wrong
result.

**enforced by.** `a static variable of a header is one variable` and `a cell and
the runtime share the global variables of a header` in
`carp-session/test/cell-build.carp`.

---

## calling c

### 52. a registered c function takes a function pointer, every other callee a `Lambda` [semantic]

a function is a `Lambda` struct, and c functions know only its `callback`. so a
function argument of a `register`ed function is passed as `.callback`, as in the
reference, while templates and functions defined in carp get the struct. each
backend decides this in a place of its own: `passes-callback?` for the call in
c, and `llvm-append-named-wrapper!` for the wrapper in the llvm backend's shim.
a cell of a session can call a registered function that only an earlier cell
declares. the wrapper is then made from the call, and the function counts as
registered unless it is a template (`*llvm-template-symbols*`).

this happens at direct calls only. a call through a function value does not know
its callee and passes the `Lambda`, so a registered function that takes a
function must not become a value: `Specialize.takes-callback?` rejects it for
both backends and for sessions, at the concrete type of the use. it also rejects
the one use that would work, passing such a function to another registered
function.

a closure with captures loses its environment on the way. its callback takes the
environment as first argument, so it works only if c passes it there, for
example as user data obtained with `Function.unsafe-env-ptr`. the call moves the
closure, and carp never deletes its environment, because nothing says when c is
done with it.

**failure mode.** clang rejects a `Lambda` where the parameter is a function
pointer. it accepts one for a variadic parameter, and a `.callback` where a
template reads the environment fails at run time only, like a call through a
value.

**enforced by.** `foreign-callback.carp` in `carp-llvm-backend/test/memory` under
both backends, `carp-llvm-backend/test/incremental-abi.carp` for later cells, and
`rejects-callback-functions-as-values?` in the specialize suite.

### 53. a function value is called at its carp type, which a c function need not have [semantic]

a call through a `Lambda` casts the callback to the carp type of the value. the
prototype of a `register`ed function can differ from that type: a variadic
function gets its arguments elsewhere and promoted, and others are converted at
a direct call only because clang sees the prototype. nothing in the program says
which functions these are. so the c backend emits a caller with the registered
type for every such function that is used as a value (`foreign-callers`), and
`CARP_FOREIGN_CALLBACK` lets clang choose it unless the c name already has that
type.

a name can also be an address that nothing calls, such as `SIG_IGN` or `NULL`. c
compares it, so it must reach c unchanged. `CARP_FOREIGN_CALLBACK` keeps every
constant address and every `void*`.

**failure mode.** nothing is reported. a float arrives as `0.00`, and a handler
that should be ignored is called at address 1.

**enforced by.** `foreign-value.carp` in `carp-llvm-backend/test/memory` under
both backends for variadic functions, and `c-functions-are-values` in
`carp-session/test/cell-build.carp` for other prototypes and for addresses.

### 55. llvm code passes c functions what their prototypes ask for [semantic]

a `register` form gives the types that carp uses, and the c prototype can have
others. a c compiler converts between them. llvm does not, and does not report
anything. so the llvm backend compares the two and calls a function directly only
if they agree. otherwise the call and the function value go through c:
`llvm-converted?` and `llvm-callee-symbol!` decide for a signature without
aggregates, and wrappers (`_carpabi`, `_carpmacro_`) are c already. a new way to
call a c function from llvm code has to ask too.

the types come from `ForeignLayouts.query`, so a function is only checked if its
header is included. c rejects some pairs, for example a `void` function that is
registered with a result, and then the shim does not compile, as with the c
backend.

even if the types agree, a c function can rely on its caller to extend an
argument that is smaller than an `int`. `llvm-extend-arguments!` marks these at
calls of symbols and of function values.

**failure mode.** the program prints a wrong number: the upper half of a `long` is
whatever the register held, and a double is read from a register that nothing
wrote. an argument that is not extended is only wrong if the c side is optimized.

**enforced by.** `converted-arguments.carp` in `carp-llvm-backend/test/memory` and
`carp-llvm-backend/test/converted-call.carp`, which also covers cells and function
values.
