# carp-derive

`Derive` generates what the compiler defines for a program's types before
inference: record accessors, copies, deletes, `str` and `prn`, and the body of
`Pair.init-from-refs`. `foreign-types.carp` supplies c representations and
accessor bodies for registered external types.

derivation works one type at a time. `Derive.types` groups a module's
constructors by type, `Derive.facts` collects what deriving a type reads of
the rest of the program (which types own memory, which have a deleter of their
own, which functions and builtins the program defines), and
`Derive.type-definitions` returns what one type adds as `DerivedDefinitions`.
`Derive.with-derived` adds those to the module, and `Derive.module` does all of
it in one call. a program keeps each type's definitions with the type, so a
client can tell which type a derived function belongs to.

a concrete type that owns memory gets its own deleter and copy, unless it has
a deleter of its own. a generic type gets one deleter, one copy and one `str`
for all its instances, which specialization instantiates where an instance is
used. the generic copy copies a field of a type variable through
`member-copy`, which specialization turns into the `copy` of the type the
variable stands for, or into a plain read when that type owns no memory, as
the reference's derived copies blit such fields. the generic `str` renders
such a field through `member-prn`, which becomes the `prn` of that type.
