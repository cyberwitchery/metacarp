#!/usr/bin/env bash
# Starts the language server and talks to it over its protocol, with the real
# Core.
#
# The server is the compiler binary: CARP_COMPILER if set, otherwise
# out/metacarp, which run-assurance.sh bootstrap rebuilds from the current
# source.
set -euo pipefail

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
compiler=${CARP_COMPILER:-}
carp_root=${CARP_ROOT:-${CARP_DIR:-"$repo_root/../../carp"}}
core_dir=${CARP_CORE_DIR:-"$carp_root/core"}

if [[ "$(uname -s)" == "Linux" ]]; then
  ulimit -s 524288
fi
cd "$repo_root"
if [[ -z "$compiler" ]]; then
  "$script_dir/run-assurance.sh" bootstrap
  compiler="$repo_root/out/metacarp"
fi
python3 carp-lsp/test/lsp.py "$compiler" "$core_dir" -v
