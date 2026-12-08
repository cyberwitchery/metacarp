#!/usr/bin/env bash
# Build generations 2 and 3, require their generated C to be identical, and
# run a program the generation-2 compiler built.
#
# The compiler checked is the one main.carp builds. CARP_FIXED_POINT_ENTRY
# names another entry, relative to the repository: the release build checks
# bootstrap.carp, and names its generation 2 with CARP_FIXED_POINT_NAME.
#
# Generation 2 is built as strict C99 with -Wall: the typedef redefinitions
# C11 allows are errors here, so emitted C stays portable to older compilers.
# The work directory keeps a provenance file naming what produced it.
set -euo pipefail

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
compiler=${CARP_COMPILER:-"$repo_root/out/metacarp"}
entry=${CARP_FIXED_POINT_ENTRY:-main.carp}
name=${CARP_FIXED_POINT_NAME:-metacarp}
carp_root=${CARP_ROOT:-${CARP_DIR:-"$repo_root/../../carp"}}
core_dir=${CARP_CORE_DIR:-"$carp_root/core"}
work_dir=${CARP_FIXED_POINT_OUT:-}

if [[ ! -x "$compiler" ]]; then
  printf 'compiler not executable: %s\n' "$compiler" >&2
  exit 2
fi
if [[ ! -d "$core_dir" ]]; then
  printf 'Carp core not found: %s\n' "$core_dir" >&2
  exit 2
fi

cleanup=false
if [[ -z "$work_dir" ]]; then
  work_dir=$(mktemp -d "${TMPDIR:-/tmp}/carp-fixed-point.XXXXXX")
  cleanup=true
else
  mkdir -p "$work_dir"
fi

cleanup_work_dir() {
  if $cleanup; then
    rm -rf "$work_dir"
  fi
}
trap cleanup_work_dir EXIT

if [[ "$(uname -s)" == "Linux" ]]; then
  ulimit -s 524288
fi

gen2_c="$work_dir/gen2.c"
gen2_compiler="$work_dir/$name-gen2"
gen3_c="$work_dir/gen3.c"
smoke_c="$work_dir/hello.c"
smoke_binary="$work_dir/hello"

hash_file() {
  if command -v sha256sum >/dev/null; then
    sha256sum "$1" | awk '{ print $1 }'
  else
    shasum -a 256 "$1" | awk '{ print $1 }'
  fi
}

# _DEFAULT_SOURCE keeps the POSIX declarations core's headers use visible
# under -std=c99 on glibc.
strict_flags=(-O2 -std=c99 -D_DEFAULT_SOURCE -Wall -Werror=typedef-redefinition)

# The compiler builds generation 2 itself, so the flags its source asks for
# (libLLVM, libedit, the stack size) reach clang; the strict flags go in beside
# them. Its includes resolve against the repository.
cd "$repo_root"
"$compiler" -c "$core_dir" -o "$gen2_c" "$entry"
CARP_EXTRA_CFLAGS="${strict_flags[*]} ${CARP_EXTRA_CFLAGS:-}" \
  "$compiler" -c "$core_dir" -b -o "$gen2_compiler" "$entry"

"$gen2_compiler" -c "$core_dir" -o "$gen3_c" "$entry"
cmp "$gen2_c" "$gen3_c"
fixed_point_hash=$(hash_file "$gen2_c")
printf 'fixed point: gen2 and gen3 C are byte-identical (%s)\n' \
  "$fixed_point_hash"

"$gen2_compiler" -c "$core_dir" -o "$smoke_c" examples/hello.carp
clang "${strict_flags[@]}" -I "$repo_root" -I "$core_dir" \
  -o "$smoke_binary" "$smoke_c" -lm
smoke_output=$("$smoke_binary")
if [[ "$smoke_output" != "OK" ]]; then
  printf 'bootstrap smoke expected OK, got: %s\n' "$smoke_output" >&2
  exit 1
fi
printf 'bootstrap smoke: OK\n'

{
  printf 'source_revision=%s\n' \
    "$(git -C "$repo_root" rev-parse HEAD 2>/dev/null || printf unknown)"
  printf 'input_compiler_sha256=%s\n' "$(hash_file "$compiler")"
  printf 'fixed_point_c_sha256=%s\n' "$fixed_point_hash"
  printf 'core_dir=%s\n' "$core_dir"
} >"$work_dir/bootstrap-provenance.txt"
