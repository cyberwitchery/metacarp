# carp-infer

`carp-infer` performs hindley–milner-style inference for the resolved core
subset. it handles calls, conditionals, lexical lets, lambdas, and explicit
annotations. top-level functions and values are inferred in the order they
read each other: each group of mutually recursive definitions is predeclared,
inferred together, unified, and generalized before the definitions that read
it. a value is typed by its body, so each reader uses it at its own type. it
records the types of global calls, solved, for specialization.

registered builtins and interface signatures seed the inference environment as
polymorphic schemes. declaration variables use a separate identity space, so
they instantiate safely alongside inference variables.

reference declarations retain implicit, named, or static `CoreLifetime`
syntax. named lifetimes such as `(Ref String a)` share one quantified
`MonoLifetime` identity wherever `a` occurs; implicit references receive
distinct stable identities. lifetime constraints pass through generalization,
instantiation, unification, and the final solver snapshot.
local let-bound and top-level value lifetimes are not generalized, so repeated
uses retain one borrow identity. string and pattern literals carry `static`.

`Infer.module-recovering` is the entry the compiler uses. it infers a module
against the schemes of the globals it reads but does not define, which is how a
program infers again only the definitions an edit touched, and it goes on after
errors: an expression that fails gets the type its place wants, a group of
definitions that fails keeps its signatures, and neither is blamed on what uses
it. `Infer.module` is the same with no outside schemes, failing at the first
error.

ownership constraints and full carp type syntax remain later gates.

```bash
carp -x test/carp-infer.carp
```
