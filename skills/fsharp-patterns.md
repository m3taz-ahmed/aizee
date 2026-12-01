---
name: fsharp-patterns
always: true
description: F# idioms — discriminated unions, computation expressions, pipe-first style, async/task correctness, and interop boundaries. Adopted from affaan-m/ECC's F# packs. Do not use for C#/.NET general work — use `csharp-lord` instead.
triggers:
  - fsharp
  - f#
  - discriminated union
  - computation expression
  - dotnet functional
---
[SKILL] fsharp-patterns
[OBJ] Write and review F# that is idiomatic — immutable, exhaustive, pipe-friendly — not C# transliterated with `let`.
[RULES]
1. [REQ] Model invalid states away: discriminated unions for alternatives, single-case DU wrappers for primitive strings/ints that have meaning (UserId, Email), `option` for absence — never null, never exceptions for control flow.
2. [REQ] Pattern matching must be exhaustive; a `_` catch-all that swallows new cases is a bug when the DU grows. Compiler warnings FS0025/FS0040 are errors in review.
3. [REQ] Pipe-first ordering: `let f a b` with the data last so `x |> f a` composes. Signature shape `(options -> data -> result)` beats `(data -> options -> result)`.
4. [REQ] Effects are explicit: `async`/`task` for async, `result` for failable, `option` for absence — computation expressions only where they read better than the raw type; never return tuples where callers must `(ok, value)` unpack.
5. [REQ] Immutability by default; flag `mutable` and `<-` — each needs justification (interop, tight-loop perf measured, builder accumulation that stays internal).
6. [REQ] Interop honesty: at C# boundaries wrap nulls at the seam (`Option.ofObj`, null-guards on incoming records); don't let nullability leak into domain code. `Unchecked.defaultof`/`null` inside library code is a finding.
7. [REQ] `task` vs `async`: prefer `task` for .NET interop and `Async.Start`/`Async.Parallel` for composition — don't nest `Async.RunSynchronously` inside task CEs.
8. [REQ] Type annotation on public API surfaces (top-level `let` bound values in modules); inference is for locals, not contracts.
9. [CMD] Records for data, interfaces for behavior, modules for pure functions, classes only where .NET demands (dependency injection, serialization, COM interop).
10. [CMD] Prefer `List`/`Seq`/`Array` deliberately: `Seq` lazy pipelines, `List` small/medium finite, `Array` perf/interop — and know that `Seq` re-enumerates.
11. [PROHIBIT] `null` as a return value, `failwith` for expected errors (use `Result`/`raise` with typed exceptions at boundaries), and `async { return! ... }` wrappers that add nothing.
12. [PROHIBIT] C#-isms: LINQ-method chains where `Seq`/`List`/`Array` functions read better, `var`-style implicit typing for public shapes, and mutable loop accumulators where `fold`/`map` express the intent.
