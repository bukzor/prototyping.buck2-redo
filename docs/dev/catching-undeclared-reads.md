# Catching scripts that read what they did not ask for

A redo script that reads a file without asking for it can leave a stale output.
[redo-scripts][redo-scripts] blocks the common ways, but is not a sandbox.

**bukzor's idea: let remote execution catch it.** A remote worker has only the declared
inputs, so a script that reads anything else in the project fails there. If all that can run
remotely does, at least in CI, then cheating fails early. **Untested**: nothing here has run
remotely yet.

- **Local fallback must be off.** buck2 can rerun a failed remote action locally, where the
  cheat works. An executor with `local_enabled = False` cannot.
- **Do not share results of local runs** (`allow_cache_uploads`). A cheater's output would
  then be found in the cache, and never run remotely.
- **It misses** a script that tests whether a file exists and carries on without it, and
  one that reads the worker's own tools, clock or network.
- It would also check [paused scripts][restarts], which are local only: the remote run
  restarts, and should give the same output.

Without a remote service, a local sandbox such as bubblewrap could do the same on Linux.

[redo-scripts]: ../../poc/redo-scripts/README.md
[restarts]: avoiding-restarts.md
