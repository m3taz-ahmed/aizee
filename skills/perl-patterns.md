---
name: perl-patterns
always: true
description: Modern Perl 5 — strict/warnings hygiene, signatures, context traps, regex safety, and CPAN-era conventions that still hold. Adopted from affaan-m/ECC's Perl packs. Do not use for Perl6/Raku — different language.
triggers:
  - perl
  - perl5
  - cpan
  - mojolicious
  - perl script
---
[SKILL] perl-patterns
[OBJ] Write and review Perl that is strict-safe, context-aware, and free of the classic Perl footguns — grep-map-chomp-era mistakes that still ship today.
[RULES]
1. [REQ] `use strict; use warnings;` in every file — no exceptions, including one-liners being moved into modules and legacy scripts being touched. `use feature 'signatures'` or `sub ($a, $b)` over manual `my ($a, $b) = @_` on new code.
2. [REQ] Context is the classic trap: `wantarray`, scalar/list context mismatches (`my $x = func()` vs `my ($x) = func()`), `localtime` and `<FH>` in scalar context — flag every place where the same call returns different types by context.
3. [REQ] Three-arg `open` with lexical handles: `open my $fh, '<', $file or die "$file: $!"` — never bareword handles, never two-arg open. Check `$!` in the error, always.
4. [REQ] Regex safety: `/x` on anything non-trivial, capture groups `$1` checked before use (unmatched = undef), `\Q...\E` or `quotemeta` on interpolated user data, and no `$&`/`$'`/`$`` (performance poison in old perls).
5. [REQ] `my` scoping: `our` only for genuine package globals, `local` only for dynamic scoping you can explain, and `state` (5.10+) for persistent locals — never `my` inside conditions relied on later.
6. [REQ] `eval` for exceptions, checked: `eval { ... }; if (my $e = $@) { ... }` — and $@ is clobbered fast, copy it immediately. Prefer `Try::Tiny`/`Syntax::Keyword::Try` on modern perls.
7. [REQ] Unicode/bytes: `use utf8` in source with UTF-8 literals, `Encode::decode`/`encode` at I/O boundaries, `binmode` or `open` layers (`:encoding(UTF-8)`) on handles — mixing is a mojibake factory.
8. [REQ] References and deep data: `->` dereference style consistent, no symbolic refs (`$$name`), `ref`/`reftype` checks before dereferencing untrusted input, and `clone`/`dclone` not manual copy of nested structures.
9. [CMD] Modern module preferences: Moo/Moose for OO, `Path::Tiny` over `File::Spec`, `Time::Piece`/`DateTime` over `localtime` arithmetic, `JSON::PP` for JSON, `Try::Tiny` for exceptions.
10. [CMD] `say` over `print "...\n"`, `//` over `defined(...) ? ... : ...`, `state` over outer-`my` closures — the 5.10+ conveniences exist for a reason.
11. [PROHIBIT] `-w` flag or `use vars` (both pre-strict era), `&func()` call style (bypasses prototypes, inherits `@_`), and `grep`/`map` in void context for side effects.
12. [PROHIBIT] Regex-based HTML/JSON/config parsing — use the module; a regex that "works" on the sample data is still wrong.
