# carp-source

stable source identities and byte spans shared by the parser, compiler ir, and
tooling apis.

- `SourceInput` pairs caller-provided identity with exact utf-8 source text.
- `SourceSpan` is a half-open byte range into that identified source.

the package deliberately has no reader or compiler-phase dependency. surface
syntax converts reader positions into these spans, and later phases retain them
through provenance tables.
