# carp-specialize

`carp-specialize` turns inferred concrete global call signatures into a
deduplicated set of specialization instances, keyed by resolved binding id and
concrete function type. it is demand-driven: unused polymorphic definitions do
not produce instances.

it starts at top-level calls and traverses global calls in each newly added
specialized body. recursive instance edges terminate through the same
binding/signature deduplication.

specialized expression types preserve lifetime identities. instance
deduplication uses runtime representation equality, so lifetime-only
differences do not create duplicate bodies or colliding c symbols.

an interface call is resolved to a matching registered implementation before
an instance is emitted. builtins are leaf instances; functions continue to
contribute body dependencies.

`Specialize.part-with-context` specializes a module that holds only some of a
program's definitions, which is how a program specializes what an edit changed
without assembling all of itself. a use of a definition the module does not
hold gets an instance with no body, and the demand for it comes back with the
instance's symbol, to be specialized in a part that holds the definition.

specialization goes on after an error. a demand that fails takes the body of
the instance it came from with it, an instance whose own body cannot be
specialized keeps its symbol and gets no body, and the errors come back with
the result. the entries that specialize a whole program return the first.

`Specialize.prepare` builds an invocation-owned `SpecializeContext` for one
unchanged core/inference input. it owns the scheme index, owner and call buckets, interface implementation buckets, the
ownership facts of the module, and a snapshot of native naming policy. the
driver reuses this context for named roots, specialization/ownership closure
rounds, and echo demands, and ownership planning reads the same facts. the
array templates ask the facts whether an element type owns memory before they
depend on its deleter.

`SpecializationDemands` retains deduplicated copier and deleter requests across
ownership-closure rounds. `Specialize.module-with-demands` borrows these streams
and seeds its work queue in deleter, copier, then named-seed order. the driver
adds requirements and decides convergence; specialization owns request storage
and does not call ownership. existing specialization entry points keep their
arguments and results.

each materialization call owns a separate `SpecializeWork`: instance buckets,
the expression positions of the owner it is looking at, and exact-type
interface dispatch results. it releases that work before ownership planning.
inference hands over trace types with no substitution left to apply, so
specialization reads them as they are.

call and expression ids repeat across owners. expression positions are rebuilt
per owner; indexed hits still check the complete reference identity. dispatch
keys retain lifetimes and variable identities, which `Type.render` omits.
the legacy naming setters change defaults for future contexts; prepared
contexts retain their own snapshots. other compiler services still require
serialized invocations.

the pattern-slot entry points remain as compatibility facades over
`PatternTyping` in `carp-types/pattern-typing.carp`. that library owns typing
of bound and ignored payloads and the corresponding masked pattern rewrite.
ownership obtains both slot sets in one traversal; backend lowering requests
only ignored slots.

`captures.carp` provides read-only `CaptureAnalysis`: free bindings of one
lambda or all closures in a concrete module. ownership closure and backend
lambda lifting use the same lexical binding rules. analysis does not rewrite
bodies or allocate native symbols.

```bash
carp -x test/carp-specialize.carp
```
