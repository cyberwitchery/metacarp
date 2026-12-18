# carp-program

`carp-program` represents a carp program as an ordered list of inputs together
with the results of every compiler phase for them: the forms of each input, the
expansion of each form, the definitions that the expansions declare, the
resolved and typed form of each definition, and the specialized instances
reachable from the program's roots. the batch compiler, sessions, the REPL and
the language server all work on a `Program`, so a file compiled from the
command line and the same file open in an editor go through the same analysis.

an input is a file or a cell (`ProgramInput`, with an `InputUse` that says
which). the top-level forms of a file run at compile time and its `load` forms
are followed. the forms of a cell are runtime code. core gets no special
treatment: its files are the first inputs of a program and are loaded like any
other file.

`Program.derive` builds a program from its root inputs and calls a loader
callback for each file that a `load` form refers to. every phase recovers from
errors, so a program with a form that does not parse, a type that does not
resolve or an ill-typed definition still has its other forms expanded, resolved
and typed. each error is stored as a `Diagnostic` on the input, form or
definition it belongs to, or as a finding of the program if it belongs to none
of them. `Program.all-diagnostics` returns them in program order.

`Program.with-inputs` returns a new version of a program with some inputs
replaced, and the differences between the two versions as `ProgramChange`
values. it reuses the results that the change cannot affect, phase by phase.

expansion works on units. a unit is a top-level form, or one form in the body
of a `(defmodule Name ...)`, so an edit inside a module affects only the form
it is in. expanding a unit records what it read and what it changed in the
compile-time environment. a later unit that read nothing the edit changed is
not expanded again; its recorded changes are replayed.

a definition keeps its resolved form if its form expanded to the same syntax
and every name lookup that resolution recorded for it still gives the same
result. a form that only moved keeps its records, and the spans in them are
shifted when they are read.

inference results are reused unchanged if no definition was resolved again and
the program's types and includes are the same. if the only definitions that
changed are functions, values and top-level expressions, and none of the added
or removed ones changes the program's declarations, inference runs again only
for the definitions that were resolved again and the definitions in a recursive
group with one of them. if that changes the scheme of a global, the definitions
that refer to the global are inferred again too, until no scheme changes. in
every other case the whole program is inferred again.

`Program.with-instances` specializes the program, starting from the functions
named as roots, and checks the ownership of every instance. an instance is a
global at a concrete type: a function or value with its specialized body, or a
builtin together with the instances its implementation needs. an instance is
reused, and not checked again, as long as the definition it was specialized
from and everything that interface dispatch depends on are unchanged. only the
missing instances are specialized: roots without an instance, and instances
that a reused instance needs and that no longer exist. specialization runs in
rounds, each over the part of the program that contains the requested
definitions, so the cost of an edit depends on the instances it changes and not
on the size of the program.

ids are unique within the process, so two versions of a program never use the
same id for different things. a global keeps its id across versions as long as
the program has a definition of the same kind and name, so a client can keep
ids between edits.

`ProgramQuery` implements the queries an editor needs, on the records of a
program. `describe` returns the name at an offset with its kind, type and
documentation, for hover, and `complete` returns the completions at an offset.
`name-at` returns the name at an offset and what it stands for: a binding, a
module or type, or a macro or dynamic binding. each part of a qualified name is
a name of its own, so `Point` in `Point.x` stands for the type. `definition-site`
returns the span of its definition and `sites` all its occurrences, including
`set!` targets, pattern constructors and declaration forms. `rename-sites`
returns the spans to replace in order to rename it. a function that a type
declaration derives is defined at the field, the case or the type name it is
derived from. `identity` and `name-as` carry a name from one program to another
that includes the same file. `symbols` lists the
definitions in a file, and `signature-at` returns the call around an offset,
for signature help. `roles` returns the role of every name in a file, and
`uses` the globals that an input refers to.

```bash
carp -x test/carp-program.carp
```
