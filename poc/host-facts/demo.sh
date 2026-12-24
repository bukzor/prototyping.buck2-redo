#!/bin/bash
# Reproduces the POC evidence. This script is a test harness only: it edits
# the host stand-ins (what "the host changing" means here) and runs plain
# `buck2 build`, reporting what ran. It drives nothing Buck2 needs; the user
# command under test is just `buck2 build //live:listing`.
set -euo pipefail
shopt -s failglob
export DEBUG="${DEBUG:-0}"

onerror() {
  error="$?"
  echo >&2 "ERROR($error)"
  exit "$error"
}
trap onerror ERR

W="$(cd "$(dirname "$0")" && pwd)"
P="$W/workspace"
# relative to $P, where the script runs
H=../out-of-tree/host
PRISTINE=../out-of-tree/host-pristine
TRASH="$W/../../trash/host-facts-demo"
LOG="$TRASH/demo-last-build.log"
EVLOG="$TRASH/demo-last-build.json-lines"

buck2() { "$P/bin/buck2" "$@"; }

set_version() { sed -i "s/^VERSION_ID=.*/VERSION_ID=$1/" "$H/etc/os-release"; }

# Build quietly; on failure show the log.
b() {
  rm -f "$EVLOG"
  buck2 build --event-log "$EVLOG" "$@" </dev/null >"$LOG" 2>&1 || { cat "$LOG"; return 1; }
}

# Actions the last command executed, one line.
ran() {
  buck2 log what-ran "$EVLOG" </dev/null 2>/dev/null | cut -f2 | sed 's/ (<unspecified>)//; s/^root//' |
    sort | paste -sd' ' | sed 's/^$/(nothing)/'
}

art() { find "$P/buck-out/v2/art" -path "*/$1" -print0 | xargs -0 cat; }

ms() { echo $(( ($(date +%s%N) - $1) / 1000000 )); }

if (( DEBUG > 0 )); then
  set -x
fi

cd "$P"
mkdir -p "$TRASH"
# the config include under test (see .buckconfig)
printf '[host_os_release]\n<file:%s>\n' "$(cd "$H/etc" && pwd)/os-release" > .buckconfig.local
# the symlinks under test: buck2 rejects a relative one that leaves the project
ln -sfn "$(cd "$H/etc" && pwd)/os-release" ext/os-release
ln -sfn "$(cd "$H/bin1" && pwd)" ext/bin1
cp "$PRISTINE/os-release" "$H/etc/os-release"
find "$H/bin1" "$H/bin2" -name powershell.exe -delete
buck2 kill </dev/null >/dev/null 2>&1

echo '== 1. Channels that do NOT see host changes =='
STALE=(//facts:os_release_naive //facts:powershell_naive //facts:os_release
       //ext:os_release_symlink //ext:powershell_symlink)
b "${STALE[@]}"
echo "first build ran: $(ran)"
set_version stale-test
printf '#!/bin/sh\n' > "$H/bin2/powershell.exe"; chmod +x "$H/bin2/powershell.exe"
b "${STALE[@]}"
echo "after host change, ran: $(ran)"
echo "host VERSION_ID now: $(sed -n 's/^VERSION_ID=//p' "$H/etc/os-release")," \
     "host powershell.exe: $H/bin2/powershell.exe"
for t in facts/__os_release_naive__/os_release_naive.txt facts/__os_release__/os_release.txt \
         ext/__os_release_symlink__/os_release_symlink.txt; do
  echo "  $t: $(art "$t" | sed -n 's/^VERSION_ID=//p')"
done
for t in facts/__powershell_naive__/powershell_naive.txt ext/__powershell_symlink__/powershell_symlink.txt; do
  echo "  $t: $(art "$t")"
done
echo "  config seen by buck2: $(buck2 audit config host_os_release.VERSION_ID </dev/null 2>/dev/null | sed -n 's/^ *//; /VERSION_ID/p')"

echo
echo '== 2. The self-ticking design: buck2 build //live:listing //live:os_listing =='
cp "$PRISTINE/os-release" "$H/etc/os-release"
find "$H/bin1" "$H/bin2" -name powershell.exe -delete
buck2 kill </dev/null >/dev/null 2>&1
b //live:listing //live:os_listing; echo "cold build ran:               $(ran)"
b //live:listing //live:os_listing; echo "no host change, ran:          $(ran)"
b //live:listing //live:os_listing; echo "no host change, ran:          $(ran)"
set_version 9.9.9
b //live:listing //live:os_listing; echo "VERSION_ID -> 9.9.9, ran:     $(ran)"
echo "  facts.json: $(art live/__doc__/facts.json | jq -c '{VERSION_ID: (.os_release | capture("VERSION_ID=(?<v>[^\n]*)").v), powershell}')"
printf '#!/bin/sh\n' > "$H/bin2/powershell.exe"; chmod +x "$H/bin2/powershell.exe"
b //live:listing //live:os_listing; echo "powershell.exe appears, ran:  $(ran)"
echo "  facts.json: $(art live/__doc__/facts.json | jq -c '{VERSION_ID: (.os_release | capture("VERSION_ID=(?<v>[^\n]*)").v), powershell}')"
cp "$H/etc/os-release" "$TRASH/os-release.copy"; cp "$TRASH/os-release.copy" "$H/etc/os-release"
b //live:listing //live:os_listing; echo "os-release rewritten, same bytes, ran: $(ran)"
rm "$H/bin2/powershell.exe"
b //live:listing //live:os_listing; echo "powershell.exe removed, ran:  $(ran)"
echo "  listing.txt: $(art live/__listing__/listing.txt | paste -sd' ')"

echo
echo '== 3. Cost (wall ms) =='
warm=(); for _ in 1 2 3 4 5 6 7 8 9 10; do t=$(date +%s%N); b //live:listing; warm+=("$(ms "$t")"); done
echo "warm, //live:listing (3 gather actions each time): ${warm[*]}"
base=(); for _ in 1 2 3 4 5 6 7 8 9 10; do t=$(date +%s%N); b //facts:os_release_naive; base+=("$(ms "$t")"); done
echo "warm, true no-op target (nothing runs):           ${base[*]}"
cold=(); for _ in 1 2 3; do
  buck2 kill </dev/null >/dev/null 2>&1
  t=$(date +%s%N); b //live:listing; cold+=("$(ms "$t")")
done
echo "cold daemon, //live:listing:                       ${cold[*]}"

buck2 kill </dev/null >/dev/null 2>&1
cp "$PRISTINE/os-release" "$H/etc/os-release"
