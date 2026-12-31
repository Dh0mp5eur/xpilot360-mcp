#!/usr/bin/env bash
# tests/run.sh: everything on the PC, the game-side code in PowerPC under qemu. No contact with the console.
set -eu
T="$(cd "$(dirname "$0")" && pwd)"; O="$T/../build"; mkdir -p "$O"; O="$(cd "$O" && pwd)"
powerpc-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror -DXDEV_PAD_HOST_TEST -I"$T/../jeu" -I"$T" -o "$O/guest" "$T/guest.c" "$T/../jeu/xdev_pad.c" "$T/../jeu/xdev_control.c" -pthread
p=()
export PYTHONDONTWRITEBYTECODE=1
# Together: each series has its own ports, below 32768: above, Linux takes some for outgoing connections
for t in manette essai mcp; do timeout 100 python3 "$T/test_$t.py" "$O" >"$O/$t.txt" 2>&1 & p[${#p[@]}]=$!; done
rc=0
for i in "${p[@]}"; do wait "$i" || rc=1; done
for t in manette essai mcp; do echo "== $t"; cat "$O/$t.txt"; done
find "$O" -maxdepth 1 -name 'tmp*' -exec rm -rf {} +
exit $rc
