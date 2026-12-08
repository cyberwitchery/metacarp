#!/usr/bin/env bash
# Exercise the terminal REPL against real Core, including PTY input. Runs on
# macOS and Linux.
#
# The REPL checked is the compiler itself: CARP_COMPILER, or out/metacarp
# after run-assurance.sh bootstrap has rebuilt it from the current source.
set -euo pipefail

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
compiler=${CARP_COMPILER:-}
carp_root=${CARP_ROOT:-${CARP_DIR:-"$repo_root/../../carp"}}
core_dir=${CARP_CORE_DIR:-"$carp_root/core"}
compiler_args=()
if [[ -n "${CARP_READER_SOURCE:-}" ]]; then
  if [[ ! -f "$CARP_READER_SOURCE" ]]; then
    printf 'reader override not found: %s\n' "$CARP_READER_SOURCE" >&2
    exit 2
  fi
  compiler_args+=(--package-override "git@github.com:carpentry-org/carp-reader@0.5.0=$CARP_READER_SOURCE")
fi

if [[ "$(uname -s)" == "Linux" ]]; then
  ulimit -s 524288
fi
cd "$repo_root"
if [[ -z "$compiler" ]]; then
  "$script_dir/run-assurance.sh" bootstrap
  compiler="$repo_root/out/metacarp"
fi
test_dir=$(mktemp -d "${TMPDIR:-/tmp}/metacarp-repl-check.XXXXXX")
trap 'rm -rf "$test_dir"' EXIT
for suite in input syntax paint view-snapshot wire wire-derived native/display native/pager native/browser native/wait native/service native/browse native/checkpoint native/transport native/process native/scratch native/wake; do
  binary="$test_dir/${suite##*/}"
  "$compiler" ${compiler_args[@]+"${compiler_args[@]}"} -c "$core_dir" -b -o "$binary" "carp-repl/test/$suite.carp"
  CARP_DIR="$core_dir" "$binary"
done
"$compiler" ${compiler_args[@]+"${compiler_args[@]}"} -c "$core_dir" -b -o "$test_dir/remote" carp-repl/test/native/remote.carp
"$test_dir/remote" "$compiler" "$core_dir"
python3 test/cli.py "$compiler" "$core_dir" -v
python3 carp-repl/test/repl.py "$compiler" "$core_dir" --subcommand repl -v
