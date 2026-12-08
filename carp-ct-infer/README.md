# carp-ct-infer

> **experimental, and opt-in.** nothing in the compiler calls this. it is a
> sixteenth phase that a caller invokes deliberately, kept unwired while its
> coverage is still partial. see [status](#status) for what it does not do
> yet.

`carp-ct-infer` checks the bodies of `defmacro` and `defndynamic` definitions
against the tag lattice in [`carp-ct-types`](../carp-ct-types/README.md). it
reports only provable impossibilities: an operation is rejected when the
intersection of what it requires and what it may receive is `⊥`.

it is a *checking* phase, like the borrow check rather than like inference. it
produces no type and changes no representation, so a caller that ignores it
loses only the diagnostics. that is what makes it safe to leave unwired.

## the phase

```clojure
(match (CtCheck.modules &parsed-surface-modules)
  (Result.Success _)      ;; nothing to say
  (Result.Error findings) (IO.println &(CtCheck.render-all &findings)))
```

`CtCheck.modules` registers every definition across the set before checking
any of them, so a call from one file into another resolves; `CtCheck.module`
checks one module alone. both answer in the shape the other phase libraries
use — a `Result` whose error carries a message and the `SurfaceSpan` it
belongs to:

```
ct-shape:cell:one:1: f: car argument 0 is Symbol, which can never be Seq ⊔ Collection
```

give the parse an identity with `Surface.parse-in` and the span names the file.
`CtCheck.name` returns the phase name for a driver that tags diagnostics by
phase.

## what it knows

**shapes.** literals and quoted forms have the shape the reader gave them.
`(quote (a b))` is a `List` whatever `a` and `b` are, and that is where most of
the pass's precision comes from. quasiquotation is tracked by depth: inside a
quasiquote a form is data, and `unquote` and `unquote-splicing` return to code.

**narrowing.** `T-If`: the matched branch of a conditional intersects the
subject with the predicate's tag, the default branch intersects it with the
complement. `list?`, `array?`, `string?` and `number?` narrow; `not` flips the
polarity; `and` narrows on the true branch and `or` on the false one, because
neither can say which operand decided the other. `cond` narrows each clause
against the failure of every clause before it.

**bottom.** `macro-error` has shape `⊥`, so a branch that raises contradicts
nothing. this is lemma 4.12 case (a) doing real work: without it, every
correctly guarded `(if bad (macro-error …) (car x))` would be rejected.

**resolution.** a builtin is a name the evaluator answers to, which means `car`
and `Dynamic.car` and nothing else, so a qualified `Map.length` is not
`length`. a bare name that *is* a builtin stays one no matter what the program
defines: `carp-ct-eval` tries `apply-builtin` on a call's head before it looks
the head up in the environment, so inside `(defmodule Map …)` a bare
`(length m)` is the builtin. that is the evaluator's rule, read off its
dispatch order rather than guessed.

## what it does not know

argument shapes only, never field types or function domains: those need the
component homomorphisms, which are not implemented. nothing about whether the
syntax a macro produces will resolve or type check — this is a claim about the
macro as a program, not about its expansion. nothing about effects, `set!`
through shared cells, or symbol identity, which is dynamic because expansion is
unhygienic.

the builtin table is the pass's entire soundness surface. every name it does
not mention is unconstrained, which is deliberate: a checker that guesses at
the parts of the dynamic language it does not model invents findings about
correct code.

## checking the table against the evaluator

```bash
carp -x corpus/oracle.carp
```

the domains above were first written by reading `carp-ct-eval`. that is the
wrong direction of evidence: running the checker over correct code exposes a
domain that is too strict, never one that is too permissive, and a domain that
is too permissive is exactly what lets a checker miss bugs while reporting a
clean result.

so the oracle runs the evaluator instead. for 39 builtins it evaluates a
baseline call, then substitutes each of 16 constructible shapes into each
argument position in turn, and compares what the evaluator accepted against
what the table declares — in both directions, plus the result shape.

it currently reports **0 too permissive, 0 too strict, 0 wrong result
shapes**, with 11 documented divergences. writing it found that compile-time
arithmetic is `Int` arithmetic rather than numeric, that no `String` operation
accepts a `Symbol`, that `not` had never had its domain applied at all, and that
a builtin beats a same-named definition. every one of those is a hole the
corpus run could not have shown.

the 11 divergences are one evaluator quirk: `collection-values` returns a
one-element collection for a `CharLit`, while the `Symbol`, `Int`, `String` and `Bool`
cases beside it all raise. so `(car \a)` answers `\a` and `(length \a)`
answers 1. the table refuses it on purpose, which is recorded in the oracle
with the reason.

two constraints are deliberately outside the oracle's reach. `Symbol.concat`,
`caadr` and `cdadr` restrict the *elements* of their argument rather than its
tag, and an element constraint needs the component homomorphisms this library
does not implement.

## mutation testing

```bash
CARP_CORE=$CARP_DIR/core carp -x corpus/mutate.carp
```

seven operators inject one shape error at a time into every `defmacro` and
`defndynamic` body in the corpus: a sequence operation's subject becomes a
`String` or a `Symbol`, an arithmetic operand becomes a `String`, a `String`
operation's subject becomes a `List`, an index becomes a `String`, `not` receives
an `Int`, and the branches of an `(if (list? v) …)` are swapped so that the
guarded branch lands where the guard does not hold.

mutations edit the parsed tree and render it back, so a site is always a real
argument position rather than a coincidence of spelling, and quotations are
skipped because syntax a macro emits is not code it runs. rendering without
mutating must leave the file clean, or a finding on a mutant would only be an
artifact of re-rendering.

currently **874 sites, 874 caught, 0 missed, 0 dirty controls.**

## running it over a standard library

```bash
CARP_CORE=$CARP_DIR/core carp -x corpus/run.carp
```

the corpus is the `Core.carp` load order, so the set checked is the set the
compiler would load. the runner reports rejections and also its own coverage,
because a pass that reports nothing because it examined nothing is otherwise
indistinguishable from a clean result.

against the pinned reference core (`8e190f2c`): 289 compile-time definitions,
2167 argument positions walked, 950 of them constrained, 388 with a shape
precise enough for a contradiction to be possible, spread over 129 of the 289
definitions, and 31 narrowings applied. **0 definitions rejected.** the same
holds with macro parameters tightened from `Obj` to `Syntax`, which decides 17
more positions and still rejects nothing.

the coverage line matters as much as the rejection count. before the oracle
corrected the table the same clean result came from 607 constrained positions
and 176 decided ones, across 79 definitions — so most of core was being
approved by a pass that had nothing to say about it.

## status

done and validated for what it claims; roughly a third of the way to what the
paper describes. what is missing, in the order it matters:

- **four of the five characteristic homomorphism families.** only `H` exists.
  without `I`, `J`, `D` and `C` there is no reasoning about a field's type, a
  function's domain, or its codomain: every closure is opaque, and element
  constraints like `Symbol.concat`'s are inexpressible. the paper's
  completeness result does not apply to one family alone.
- **no interprocedural inference.** every `defndynamic` and `defmacro` returns
  `⊤`. there are no schemes and no fixpoint over the definition graph, which
  is most of why 160 of core's 289 definitions have nothing decidable in them.
- **walker gaps.** `case` returns `⊤` and does not narrow; `when`, `unless`
  and `while` return `⊤`; `apply`, `eval`, `expand`, `parse`, `s-expr`,
  `members` and `hash` are unconstrained; `use` imports are not followed, so
  module-relative resolution is approximate; `defdynamic` values are
  registered but their shapes are not tracked; lambda parameters are always
  `⊤`.
- **not integrated.** no `carp-expand` or `carp-session` hook, not in
  `scripts/run-assurance.sh`, and no performance measurement.
- **validation gaps.** the oracle covers 39 of the roughly 91 names the
  evaluator answers to. `Dictionary`, `Macro` and `Collection` cannot be
  constructed by the probe set. the short-circuit domains and the narrowing
  predicates are not oracle-checked.

## tests

```bash
carp -x test/carp-ct-infer.carp
```

53 assertions: the phase api and its rendered diagnostics, the lattice laws,
the broken macros that must be rejected, and
the correct ones that must not be. every defect found while building this is a
regression test in it: `String.concat` typed as though it took two strings,
comments treated as ordinary positional children, `not` never having its
domain applied, arithmetic admitting non-`Int` numbers, `String` operations
admitting `Symbol`s, a definition wrongly shadowing a builtin, and `and`/`or`
typed as answering with a `Bool` when they answer with an operand.
