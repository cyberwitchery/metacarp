# carp-derive

`Derive` generates core declarations before inference: record accessors,
`Pair.init-from-refs`, copies, deletes, string functions, and concrete generic
instances. `foreign-types.carp` supplies c representations and accessor bodies
for registered external types.

a concrete type that owns memory gets its own deleter. a generic type gets one
deleter for all its instances, which specialization instantiates where an
instance is deleted, so an instance that only generic code makes is covered.

every derivation that generates declarations takes a `DeriveContext` followed
by its borrowed core module. the context belongs to one preparation invocation;
its identity policy and derived string-function provenance are shared across
that invocation’s passes. `CompilerFrontend` owns the semantic ordering:
typedefs, accessors, pair-refs, copies, deletes, strs, then close-generics.

reindexing consumes the newly constructed module. provenanced derivation keeps
its existing ids without making a second full-module copy; the session’s
allocator identifies generated nodes afterwards.
