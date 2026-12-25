# Avoiding restarts in redo scripts

In [redo-scripts][redo-scripts], a script that asks for a file which is not built yet is
stopped, and later runs again from the start. Ways out, none of them built yet except where
a POC is named:

- **Ask for everything at once.** Works now: 50 files cost 0.3 s, against 15 s one at a time.
- **Remember what the last build asked for**, and have it ready. Avoids most restarts, but
  not in a first build. `redo-scripts` says why it was left out: it can report a cycle that
  is gone. [recorded-deps][recorded-deps] does something like it.
- **Pause the script in a persistent worker.** buck2 can send several actions to one
  long-lived process (`WorkerInfo`). The worker keeps the script waiting inside
  `redo-ifchange`. The next attempt carries the new files, and the worker lets the script
  go on. If the worker is gone, or a file that the script already read has changed, start
  again. No patch, and buck2 still sees every dependency. **Untested**, and the most promising.
  buck2 can choose for each action: `WorkerRunInfo` takes a worker and an ordinary command
  to use [without one][workers], which here would restart. An attempt ends when its script
  asks, so a paused script holds no job slot. Workers end with the build, by default.
- **Let a running action ask buck2 for more of its declared inputs.** This is what redo does.
  A large patch: the action must give up its job slot while it waits, and caches must
  record what it asked for. A remote worker has no buck2 to ask.
- **Nested builds**, as in [blocking-deps][blocking-deps]: no restarts, but queries see
  nothing, and some cycles hang.

The limit of about 120 restarts is separate. The path of a nested dynamic action has one
number for each level (`action_key` in `app/buck2_core/src/deferred/dynamic.rs`). Hashing a
long one looks like a small patch.

[workers]: https://buck2.build/docs/rule_authors/persistent_workers/
[redo-scripts]: ../../poc/redo-scripts/README.md
[recorded-deps]: ../../poc/recorded-deps/README.md
[blocking-deps]: ../../poc/blocking-deps/README.md
