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
contribute body dependencies. a builtin whose calls the backends compile inline
has no body to refer to, so where it is used as a value, it is wrapped in a
function that calls it.

a `match` can only test for a constructor on a named type, and a `match-ref` on a
reference to one. a match on anything else, such as `()`, an `Int`, a string or
a function, always runs its first branch, and specialization turns it into a
`let`. the same happens to a `match-ref` whose first pattern is `_` or a
variable. the backends therefore never see a by-value match on a type that has
no storage or that is not a named type, and ownership tracks the borrow in a
`match-ref` variable as it does in a `let`. a by-value match on a named type
stays a match even if it tests nothing, because the end of the branch deletes
what `_` ignores.

a `register`ed c function that takes a function is an error where it is used as
a value. c expects a plain function pointer, and only a direct call passes one.

`Specialize.part-with-context` specializes a module that contains only part of
a program's definitions. a program uses it to specialize what an edit changed
without assembling all its definitions into one module. a use of a definition
that the module does not contain gets an instance without a body, and the
demand is returned together with the instance's symbol, to be specialized in a
part that contains the definition.

specialization recovers from errors. if a demand fails, the instance it came
from gets no body. an instance whose own body cannot be specialized keeps its
symbol and gets no body either. the errors are returned with the result. the
entry points that specialize a whole program return the first error.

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
the expression positions of the owner being specialized, and exact-type
interface dispatch results. it releases that work before ownership planning.
the trace types that inference returns are already fully substituted, so
specialization uses them as they are.

call and expression ids do not repeat across definitions, but the instances of
one definition share them, so the type at an expression position still gets the
instance's substitution. expression positions are rebuilt per owner, to index
one definition at a time; indexed hits still check the complete reference
identity. dispatch keys retain lifetimes and variable identities, which
`Type.render` omits. the legacy naming setters change defaults for future
contexts; prepared contexts retain their own snapshots. other compiler services
still require serialized invocations.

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
