# carp-derive

`Derive` generates the definitions that the compiler provides for a program's
types, before inference: record accessors, copies, deletes, `str` and `prn`,
and the body of `Pair.init-from-refs`. `foreign-types.carp` supplies c
representations and accessor bodies for registered external types.

derivation works on one type at a time. `Derive.types` groups a module's
constructors by type. `Derive.facts` collects the information about the rest of
the program that deriving a type depends on: which types own memory, which have
a deleter the program defines, and which functions and builtins the program
defines. `Derive.type-definitions` returns the definitions for one type as
`DerivedDefinitions`, `Derive.with-derived` adds them to the module, and
`Derive.module` does all of this in one call. a program stores the derived
definitions of each type with the type, so a client can tell which type a
derived function belongs to.

a concrete type that owns memory gets its own deleter and copy, unless the
program defines a deleter for it. a generic type gets one deleter, one copy and
one `str` for all its instances, and specialization instantiates them where an
instance is used. in the generic copy, a field whose type is a type variable is
copied with `member-copy`. specialization replaces that with the `copy` of the
field's concrete type, or with a plain read if that type owns no memory; the
reference's derived copies also copy such fields bitwise. in the generic `str`,
such a field is printed with `member-prn`, which specialization replaces with
the `prn` of the concrete type.

`str` and `prn` leave out fields of type `()`, as in the reference. a field of a
type variable is only known to be `()` in an instance. so the space before it
comes from `member-separator`, and specialization replaces both that and
`member-prn` with an empty string where the field is `()`.
