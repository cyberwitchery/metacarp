# carp-infer

`carp-infer` performs hindley–milner-style inference for the resolved core
subset. it handles calls, conditionals, lexical lets, lambdas, and explicit
annotations. top-level functions and values are inferred in dependency order:
each group of mutually recursive definitions is predeclared, inferred together,
unified and generalized before the definitions that refer to it. a value is
typed by its body, so each use can instantiate it at its own type. inference
also records the solved types of global calls, for specialization.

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

`Infer.module-recovering` is the entry point the compiler uses. it infers a
module against given schemes for the globals that the module refers to but does
not define, which lets a program infer only the definitions affected by an
edit. it recovers from errors: an expression that fails to type gets the type
its context expects, a group of definitions that fails keeps its declared
signatures, and in both cases no further error is reported for the code that
uses them. `Infer.module` does the same without outside schemes and fails at
the first error.

ownership is not checked here: `carp-ownership` plans and checks it after
specialization, on concrete types. type syntax is resolved to `CoreType` before
inference, by `carp-resolve`.

```bash
carp -x test/carp-infer.carp
```
