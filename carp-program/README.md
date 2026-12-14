# carp-program

`carp-program` holds a carp program as its inputs in order, and everything the
compiler knows about it: the forms they hold, what expanding each form gave,
the definitions those declare, what resolution and inference found for each,
and the instances its roots reach. the batch compiler, sessions, the REPL and
the language server all work on a `Program`, so a file compiled from the
command line and the same file open in an editor are analysed the same way.

an input is a file or a cell (`ProgramInput`, read as `InputUse`). a file's
top-level forms run at compile time and its loads are followed; a cell's forms
are runtime code. core is not special: it is the inputs a program starts with,
loaded like any other.

`Program.derive` builds a program from its roots, asking a loader callback for
each file a load names. every phase goes on after an error, so a program with
a broken form, a type that does not resolve or is not valid, or an ill-typed
definition still has the rest of its forms expanded, resolved and typed. what
goes wrong is a `Diagnostic` on the input, form or definition it belongs to, or
a finding of the program's types if it belongs to none;
`Program.all-diagnostics` collects them in program order.

`Program.with-inputs` returns the program with some inputs replaced, and keeps
what the change does not touch. the program expands a unit at a time: a
top-level form, or one form of the body of a module written as
`(defmodule Name ...)`, so an edit inside a module costs the form it is in.
expanding a unit records what it read and did, and a later unit that read
nothing an edit changed is done again from that record instead of being
expanded. a definition whose form expanded to the same keeps its resolution as
long as every lookup its resolution recorded still answers the same, and a
form that only moved keeps its records, whose spans are moved when they are
read. its types are kept if no definition was resolved anew and the
program's types and includes are unchanged. if only functions, values and
top-level expressions changed, and none that came or went changes what the
program declares, inference runs again only for those resolved anew, the
definitions in a recursive group with one of them, and then the readers of each
global whose scheme changed, until no reader is left out. anything else is
inferred for the whole program. the change itself is returned as
`ProgramChange` values.

`Program.with-instances` specializes the program from the functions its roots
name and checks the ownership of every instance. an instance is a global at a
concrete type: a function or value with its specialized body, or a builtin with
the instances its implementation needs. an instance is kept while the
definition it was made from and what dispatch reads are unchanged, and kept
instances are not checked again. only what is missing is specialized: the roots
without an instance, and what a kept instance uses that is no longer there.
that goes in rounds, each over the part of the program that holds the
definitions asked for, so an edit costs the instances it changes and not the
program.

ids are unique in the process, so no two versions of a program reuse one for
something else. a global keeps its id from one version to the next while a
definition of its kind and name stays in the program, so a client can hold on
to it between edits.

`ProgramQuery` answers editor questions from the records: what the name at an
offset is and its type (`describe`), what can be written there (`complete`),
what each written name is (`roles`) and which globals an input uses (`uses`).
`name-at` gives the binding a written name names, `definition-site` where it is
defined and `sites` every place it is written, `set!` targets and pattern
constructors included. `symbols` lists the definitions written in a file, and
`signature-at` the call being written at an offset.

```bash
carp -x test/carp-program.carp
```
