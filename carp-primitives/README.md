# carp-primitives

`carp-primitives` is the declarative registry of the compiler's builtins: one
table assigning each primitive a stable id, name, phase, generic signature,
and lowering — intrinsic c, a runtime call, or a parameterized template
(array/box copy, delete, and str, which demand their element-type
dependencies at specialization). it also registers the builtin interface
implementations (`copy`, `delete`, `str`/`prn`) so dispatch and derivation
find containers without special cases. every phase that needs to recognize a
builtin resolves it here by identity, never by name string.

a member of a module is only registered with its module. written without it,
`unsafe-nth` is resolved among the members of all modules, as in the reference.

some builtins have no body, because the backends compile their calls inline
(`bodiless?`). the ones that a program can also pass around as functions, such
as `Array.unsafe-nth`, are listed in `*inlined-functions*`, and specialization
wraps them in a function.

```bash
carp -x test/carp-primitives.carp
```
