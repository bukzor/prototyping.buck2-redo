# Gathering host facts with buck2 alone

Can buck2 gather facts about the host and merge them into a JSON document, with
no wrapper or second build system, never go stale, and leave consumers alone
when a fact is unchanged? [external-deps][external-deps] asks about outside
files in general and passes the time in through a wrapper; this POC allows no
wrapper logic, so an action rewrites its own input.

## Verdict

**Buck2 alone can do it, with one hack.** A plain `buck2 build //live:listing`
gathers facts from host state outside the project and never goes stale. When a
re-gathered fact is unchanged, consumers of that fact don't re-run, and
invalidation is per fact. No wrapper, nonce injector, cron job or second build
system is involved. Facts
come from outside the project, stay current, cut off early and are cheap
(evidence below).

**The hack:** a checked-in `tick` action rewrites an in-project file
(`live/tick.stamp`) every time it runs. Every fact action lists that file as an
input, so Buck2's own file watcher re-triggers every fact on the next command.
This is Buck2's version of `redo-always` plus `redo-stamp`.

**What Buck2 lacks, so the hack is needed:** a way to declare, or to watch, a
dependency outside the project. That rules out the narrow
`redo-ifchange /etc/os-release` ("re-run only if that file changed"). Every
fact is re-gathered on every build instead; only the downstream is cut off.
The results are the same, and the cost is about 10 ms per build for the three
gather actions here.

### Differences from redo

- **Cold daemon:** after a daemon restart everything re-runs, consumers
  included. Buck2 keeps no local action cache across daemons. redo keeps its
  stamps on disk.
- **Source-tree write:** the tick is an action writing into the source tree.
  Buck2 doesn't enforce against this for unsandboxed local actions, but it
  breaks Buck2's model. `local_only = True` keeps it off remote execution.
  `tick.stamp` would need gitignoring in a real repo.
- **Opting out:** a fact may skip the tick. It is then gathered once per daemon
  lifetime, which is right for facts that only change across reboots.

## The problem and its sub-problems

redo gives each fact four things: read host state; record what was read; re-check
those records on every run; cut off downstream when the value is unchanged.

| Part | Buck2 | Evidence |
|---|---|---|
| A. Read host state outside the project | **Works.** Local actions aren't sandboxed. | Section 2: `cat /abs/.../os-release`; PATH lookup over absolute dirs |
| B. Declare an outside path as an input | **Impossible.** | Absolute source path: `expected a relative path but got an absolute path instead`. `../` path: `expected a normalized path but got an un-normalized path instead` (`//abs/a`, `//abs/b`). Cells must sit inside the project; external cells are only `bundled` or `git` (`app/buck2_common/src/legacy_configs/cells.rs`). |
| C. Notice an outside change on the next command | **No built-in channel.** See C1-C3 below. | Section 1 |
| D. Something like `redo-always` | **Nothing built in.** Hence the tick. | `ctx.actions.run` has no force-rerun option (`app/buck2_action_impl/src/context/run.rs`, params at lines 268-330). BXL results are cached between commands (`BxlComputeKey` in `app/buck2_bxl/src/bxl/calculation.rs`), so even BXL's `now()` is cached. |
| E. Early cutoff | **Works**, at the action-output level. | Section 2 |

The candidate channels for C:

- **C1. The file watcher** covers the project root only (`notify` watches
  `root` recursively, `app/buck2_file_watcher/src/notify.rs:276`). An in-project
  symlink to an outside file or directory is tracked as a symlink, not by its
  target's content (`fs_hash_crawler.rs`: `// FIXME(JakobDegen): Track symlink
  targets`). I tested both the `notify` and `fs_hash_crawler` watchers; both
  stayed stale (`//ext:*`).
- **C2. An include in project config** (`<file:/abs/os-release>`, in
  `.buckconfig` or `.buckconfig.local`) is honoured, but stays stale. Project config is computed inside Buck2's
  incremental-computation engine (DICE) from the project file
  (`parse_single_cell_with_dice`), while the absolute include is read with
  plain, untracked IO (`DiceConfigFileOps` in `legacy_configs/file_ops.rs`). It
  is therefore re-read only when `.buckconfig` itself changes. Seen:
  `buck2 audit config` reported `VERSION_ID = 3.25.0` while the host file said
  3.26.0.
- **C3. User and global config** (`~/.buckconfig.d/`, `~/.buckconfig.local`,
  `/etc/buckconfig.d/`) is re-parsed every command, but includes are not
  followed (`parse_with_config_args` passes `false, /* follow includes */`,
  `cells.rs:319`). Each file also starts with no section. Tested with a fake
  `HOME` (`fakehome/`): a plain `[zzz] k = v` file loaded, the include was
  silently dropped, and a symlinked os-release (which has no section header)
  produced nothing. On top of that, the parser accepts only UTF-8 `key = value`,
  section, comment or include lines (`legacy_configs/parser.rs`). So config can
  never carry a PATH lookup or an arbitrary file.

### Assumptions, checked

| Assumption | Result |
|---|---|
| Local actions aren't sandboxed and inherit the daemon environment | Confirmed (actions read absolute host paths; `//facts:env_probe` saw the caller's `HOME`; a daemon spawned under `HOME=fakehome` carried that `HOME`) |
| Action inputs must sit inside the project | Confirmed |
| No action option forces a re-run | Confirmed |
| Config is re-read on every command, and `read_config` is tracked | **Half false.** Checked-in config is re-read only when the file watcher reports it changed, and its includes go stale. User and global config is re-read, without includes. |
| A `.buckconfig` may include a file by absolute path | True, but see C2 |
| Changing `-c` doesn't restart the daemon | Confirmed (same pid across `-c foo.bar=1` and then `=2`) |

A daemon restart was considered only to rule it out. It invalidates everything,
so it gives no early cutoff, and it costs a cold start.

## Evidence (`./demo.sh`, 2026-12-22, buck2 2026-12-15 musl)

`what-ran` is read from each build's own `--event-log`.

```
== 1. Channels that do NOT see host changes ==
after host change, ran: (nothing)
host VERSION_ID now: stale-test, host powershell.exe: ../out-of-tree/host/bin2/powershell.exe
  facts/__os_release_naive__/os_release_naive.txt: 3.23.4      (absolute read, no input)
  facts/__os_release__/os_release.txt: 3.23.4                  (C2: .buckconfig include)
  ext/__os_release_symlink__/os_release_symlink.txt: 3.23.4    (C1: symlink input)
  facts/__powershell_naive__/powershell_naive.txt: absent
  ext/__powershell_symlink__/powershell_symlink.txt: absent    (C1: symlinked PATH dir)
  config seen by buck2: VERSION_ID = 3.23.4

== 2. The self-ticking design: buck2 build //live:listing //live:os_listing ==
cold build ran:               doc listing os_doc os_listing os_release powershell tick
no host change, ran:          os_release powershell tick
no host change, ran:          os_release powershell tick
VERSION_ID -> 9.9.9, ran:     doc listing os_doc os_listing os_release powershell tick
  facts.json: {"VERSION_ID":"9.9.9","powershell":"absent\n"}
powershell.exe appears, ran:  doc listing os_release powershell tick      <- os_doc/os_listing cut off
  facts.json: {"VERSION_ID":"9.9.9","powershell":"../out-of-tree/host/bin2/powershell.exe\n"}
os-release rewritten, same bytes, ran: os_release powershell tick
powershell.exe removed, ran:  doc listing os_release powershell tick

== 3. Cost (wall ms) ==
warm, //live:listing (3 gather actions each time): 166 157 167 168 166 165 163 163 167 166
warm, true no-op target (nothing runs):           156 158 159 150 152 157 155 151 157 154
cold daemon, //live:listing:                       354 358 361
```

- **Fresh:** each host change shows up on the very next plain build.
- **Early cutoff:** `doc`, `listing`, `os_doc` and `os_listing` don't run when
  no fact changed. When only the PATH fact changed, the os-release-only consumer
  didn't run.
- **Cost:** a warm no-op takes about 160 ms, about 10 ms more than a build where
  nothing runs; most of that is the Buck2 client/daemon round trip. A cold
  daemon takes about 355 ms.

## Layout and rerun

- `workspace/` is the buck2 project. The design is `workspace/live/BUCK` plus
  the `tick`, `fact_src`, `fact_doc` and `consumer` rules in
  `workspace/facts/defs.bzl`. The failed channels are `workspace/facts/BUCK`
  (naive reads and the C2 include), `workspace/ext/` (C1 symlinks),
  `workspace/extcfg/` (C3, needs `HOME=$(realpath ../out-of-tree/fakehome)`) and
  `workspace/abs/` (B; these fail to build on purpose, so `buck2 build //...`
  fails).
- `out-of-tree/host/` holds the stand-ins for `/etc/os-release` and two PATH
  dirs. `out-of-tree/host-pristine/` is the reset copy.
- `workspace/bin/buck2` only runs the pinned buck2.
- Source citations are to facebook/buck2 commit `74e739f`.
- Rerun with `./demo.sh`, after `mise install` at the top of the repo; it also
  needs `jq`. It is a harness only: it edits `out-of-tree/host/`, writes the C2
  include and the `ext/` symlinks (all of which need absolute paths), runs
  plain `buck2 build`, and kills the daemon at the end. Logs go to
  `trash/host-facts-demo/` at the top of the repo.

[external-deps]: ../external-deps/README.md
