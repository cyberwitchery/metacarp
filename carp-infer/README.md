# carp-infer

`carp-infer` performs hindley–milner-style inference for the resolved core
subset. it handles calls, conditionals, lexical lets, lambdas, and explicit
annotations. top-level definitions are predeclared, inferred as one recursive
group, unified, then generalized. it records global call signatures together
with the final substitution for specialization.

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

two entries build on earlier inference. `Infer.module-against` infers a
transient module against the schemes of a warm base, which the session uses
for each cell. `Infer.module-resumable` and `Infer.module-from-base` instead
continue one run: the first infers a module and keeps what the second needs,
and the second infers a larger module that only adds definitions by inferring
the additions alone, on the base's substitution and with fresh variables past
the base's, so the result carries one substitution for both halves. when an
addition takes over the id of a builtin that existing code or an overload
refers to, it infers the whole module instead. the driver uses this for the
module `close-generics` extends.

`analysis.carp` owns normalized inference traces and their append-only session
storage. `InferenceAnalysis.normalize` applies the producing run’s substitution
and returns `NormalizedAnalysis`, which has no substitution. only normalized
analyses can be appended together; `append-inferred` normalizes each input
before returning an ordinary inference result. batch inference retains its
solver snapshot until this explicit conversion.

ownership constraints and full carp type syntax remain later gates.

```bash
carp -x test/carp-infer.carp
```
