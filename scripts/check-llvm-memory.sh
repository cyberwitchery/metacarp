#!/usr/bin/env bash
# Run the LLVM backend's memory fixtures under both backends.
#
# Each fixture in carp-llvm-backend/test/memory is built with --log-memory by
# metacarp, by metacarp --emit llvm, and by metacarp --emit llvm -g. A fixture
# exits non-zero when its own Debug.memory-balance check fails, and every build
# must print the same output, so a delete one backend places and the other drops
# fails here (#79). The -g build also has to get its debug info past the LLVM
# verifier, for the program and the Core it loads.
set -euo pipefail

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
metacarp=${CARP_COMPILER:-"$repo_root/out/metacarp"}
carp_root=${CARP_ROOT:-${CARP_DIR:-"$repo_root/../../carp"}}
core_dir=${CARP_CORE_DIR:-"$carp_root/core"}
fixture_dir="$repo_root/carp-llvm-backend/test/memory"

if [[ ! -x "$metacarp" ]]; then
  printf 'compiler not executable: %s\n' "$metacarp" >&2
  exit 2
fi
if [[ ! -d "$core_dir" ]]; then
  printf 'Carp core not found: %s\n' "$core_dir" >&2
  exit 2
fi

work_dir=$(mktemp -d "${TMPDIR:-/tmp}/carp-llvm-memory.XXXXXX")
trap 'rm -rf "$work_dir"' EXIT

failed=0
for fixture in "$fixture_dir"/*.carp; do
  name=$(basename "$fixture" .carp)
  for lane in c llvm llvm-debug; do
    case "$lane" in
      c) compiler=("$metacarp") ;;
      llvm) compiler=("$metacarp" --emit llvm) ;;
      llvm-debug) compiler=("$metacarp" --emit llvm -g) ;;
    esac
    # -x builds into ./out, so each lane gets its own directory
    mkdir -p "$work_dir/$lane"
    # the programs' output is compared; the build's diagnostics (clang
    # warnings naming each driver's own temporary file) go to stderr apart
    if (cd "$work_dir/$lane" \
      && "${compiler[@]}" -c "$core_dir" -x --log-memory "$fixture") \
      >"$work_dir/$name.$lane.out" 2>"$work_dir/$name.$lane.err"
    then
      printf '[ok]   %s (%s)\n' "$name" "$lane"
    else
      printf '[fail] %s (%s)\n' "$name" "$lane"
      sed 's/^/       /' "$work_dir/$name.$lane.err" "$work_dir/$name.$lane.out"
      failed=1
    fi
  done
  for lane in llvm llvm-debug; do
    if ! diff -u "$work_dir/$name.c.out" "$work_dir/$name.$lane.out" \
      >"$work_dir/$name.$lane.diff"
    then
      printf '[fail] %s: the c and %s builds disagree\n' "$name" "$lane"
      sed 's/^/       /' "$work_dir/$name.$lane.diff"
      failed=1
    fi
  done
done

exit "$failed"
