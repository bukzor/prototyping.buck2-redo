# Changing buck2 itself

The aim is an extension that supports redo-style builds and is "small and
agreeable enough to (perhaps) send upstream". `upstream.kb/` has the candidates.

None is required: [redo-scripts][redo-scripts] runs on stock buck2. A change is worth
proposing if it removes one of that POC's limits, or stands on its own.

> [!@bukzor] 2026-12-24, sensatim: agents may make GitHub forks and draft pull
> requests. bukzor reviews and thoroughly understands each one before it goes to
> anyone else.

> [!DRAFT] 2026-12-24: open drafts inside `bukzor/buck2`, against its own
> `main`. Buck2's maintainers can see a draft opened on their repo.
> Do not link to their issues in commit messages or descriptions either: GitHub shows
> the link on the issue, even from a fork.

## What the maintainers protect

Working out which targets a change affects must stay fast, so targets must not
have dependencies that a query cannot see.

- [Their docs][anon] give this as the reason dynamic dependencies are limited.
- [#710][710], generating targets from build output, was closed as "very much
  against the direction we are headed internally".
- [#55][55] calls the dynamic features "deliberately restricted", but grants that
  the gap "might be exactly what stops integrating with" Nix or Cargo.
- [#1287][1287], loading any file as TOML, raised the same worry. An allowlist in
  buckconfig, empty by default, answered it. It is still open.

A declared bound can satisfy this: queries need everything a target might depend on,
not exactly what it uses. See [finding dependencies][finding]. Their [change
detector][btd] already accepts patterns as dependencies, in an attribute named
`ci_deps`.

## Remote execution

> [!@bukzor] 2026-12-24, sensatim: how well a change fits remote execution breaks
> ties between candidates.

A remote worker gets the inputs declared before the action starts, and has no
buck2 daemon to ask for more. So it matters when dependencies are found:

- **Between actions**, as in BXL and `dynamic_actions`: fits. Every action has its
  full inputs, and so a sound cache key. buck2 downloads the file that names them.
- **Inside an action**, with a nested `buck2 build`: does not fit. The action must
  be `local_only`, though what it builds may still run remotely.

This is from reading the source. No POC has run against a remote backend.

## Sending a change

Their [`AGENTS.md`][agents] says how to write commit messages and docs. A script checks one
rule: at most 150 words before a line that starts with `**Extra:**`.

After posting, run `upstream-replies add` with the issue's URL, and bukzor's shell will say
when it moves. It takes a pull request as `/issues/NUMBER`. To look without marking replies
as read, use `gh api`: a plain `upstream-replies` marks every thread as read.

Meta requires a signed contributor agreement. Merged pull requests show as closed
on GitHub, with a `Merged` label.

[agents]: https://github.com/meta/buck2/blob/main/AGENTS.md
[redo-scripts]: ../../poc/redo-scripts/README.md
[anon]: https://buck2.build/docs/rule_authors/anon_targets/
[710]: https://github.com/meta/buck2/issues/710
[55]: https://github.com/meta/buck2/issues/55
[1287]: https://github.com/meta/buck2/pull/1287
[finding]: finding-dependencies.md
[btd]: https://github.com/facebookincubator/buck2-change-detector
