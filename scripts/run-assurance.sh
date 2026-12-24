#!/usr/bin/env bash
# The canonical local and CI assurance entry point.
#
#   run-assurance.sh bootstrap  only build generation 1 (out/metacarp)
#   run-assurance.sh stage  only build the bootstrap stage
#                           (out/metacarp-bootstrap), which needs no libLLVM
#   run-assurance.sh phase  lint and formatting, then the phase suites
#                           through generation 2
#   run-assurance.sh self   reference suite, fixed point, leaks, expansion,
#                           library linkage
#   run-assurance.sh sanitize  the reference suite and the memory fixtures
#                           again, every generated program built with
#                           AddressSanitizer
#   run-assurance.sh llvm   the LLVM backend's tests and its memory fixtures
#                           under both backends
#   run-assurance.sh all    phase and self (not sanitize or llvm, which CI
#                           runs as their own jobs)
#
# The compiler is metacarp, built from main.carp. It links libLLVM and libedit
# (see LLVM.setup), so every group but stage needs both installed.
#
# Everything is built by this compiler, not the reference: generation 1 comes
# from a seed, a compiler an earlier build of this repository produced
# (CARP_SEED_COMPILER, else the out/metacarp already here). Only with no seed,
# or one too old to build the current source, does the reference come in, once:
# it builds the bootstrap stage from bootstrap.carp, the compiler with the C
# backend only, which is the part the reference can build, and the stage builds
# generation 1. The reference itself stays for what compares against it: the
# expansion diff and the generation benchmark.
set -euo pipefail

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
group=${1:-all}
reference=${CARP_REFERENCE:-carp}
carp_root=${CARP_ROOT:-${CARP_DIR:-"$repo_root/../../carp"}}
core_dir=${CARP_CORE_DIR:-"$carp_root/core"}
compiler="$repo_root/out/metacarp"
stage="$repo_root/out/metacarp-bootstrap"

# Keep the same development package source through every compiler generation.
if [[ -n "${CARP_READER_SOURCE:-}" ]]; then
  export CARP_PACKAGE_OVERRIDES="git@github.com:carpentry-org/carp-reader@0.5.0=$CARP_READER_SOURCE${CARP_PACKAGE_OVERRIDES:+
$CARP_PACKAGE_OVERRIDES}"
fi

if [[ "$(uname -s)" == "Linux" ]]; then
  ulimit -s 524288
fi

run_style_checks() {
  if [[ "${CARP_SKIP_STYLE:-0}" == "1" ]]; then
    printf 'style checks skipped (CARP_SKIP_STYLE=1)\n'
    return
  fi
  command -v angler >/dev/null || {
    printf 'angler is required (or set CARP_SKIP_STYLE=1)\n' >&2
    exit 2
  }
  command -v carp-fmt >/dev/null || {
    printf 'carp-fmt is required (or set CARP_SKIP_STYLE=1)\n' >&2
    exit 2
  }

  mapfile_supported=false
  if [[ "$(type -t mapfile || true)" == "builtin" ]]; then
    mapfile_supported=true
  fi
  if $mapfile_supported; then
    mapfile -d '' carp_files < <(find . -name '*.carp' -not -path '*/out/*' -print0)
    angler "${carp_files[@]}"
    carp-fmt --check "${carp_files[@]}"
  else
    # macOS ships Bash 3.2, which has no mapfile. Carp filenames in this
    # repository contain no whitespace, so word splitting is safe here.
    # shellcheck disable=SC2046
    angler $(find . -name '*.carp' -not -path '*/out/*')
    # shellcheck disable=SC2046
    carp-fmt --check $(find . -name '*.carp' -not -path '*/out/*')
  fi
}

bootstrapped=false

# Find the seed: CARP_SEED_COMPILER, else a copy of the compiler already here.
# A build replaces out/metacarp, so a seed found there runs from a copy.
find_seed() {
  seed=${CARP_SEED_COMPILER:-}
  seed_copy=
  if [[ -z "$seed" && -x "$compiler" ]]; then
    # Preserve its mode over the existing, non-executable mktemp file.
    seed_copy=$(mktemp "${TMPDIR:-/tmp}/carp-seed.XXXXXX")
    cp -p "$compiler" "$seed_copy"
    seed=$seed_copy
  fi
}

drop_seed() {
  if [[ -n "$seed_copy" ]]; then
    rm -f "$seed_copy"
  fi
}

# Build the bootstrap stage from the current source: with the seed if it can,
# else through the reference.
build_stage() {
  cd "$repo_root"
  mkdir -p out
  find_seed
  if [[ -n "$seed" && -x "$seed" ]] \
    && "$seed" -c "$core_dir" --optimize -b -o "$stage" bootstrap.carp
  then
    :
  else
    printf 'no seed compiler could build the bootstrap stage; building it through the reference\n' >&2
    "$reference" -b --optimize bootstrap.carp
  fi
  drop_seed
}

# Build generation 1 from the current source, once per run.
bootstrap() {
  if $bootstrapped; then
    return
  fi
  cd "$repo_root"
  mkdir -p out
  find_seed
  if [[ -n "$seed" && -x "$seed" ]] \
    && "$seed" -c "$core_dir" --optimize -b -o out/metacarp.next main.carp
  then
    mv out/metacarp.next "$compiler"
  else
    printf 'no seed compiler could build the current source; building the bootstrap stage through the reference\n' >&2
    "$reference" -b --optimize bootstrap.carp
    "$stage" -c "$core_dir" --optimize -b -o "$compiler" main.carp
  fi
  drop_seed
  bootstrapped=true
}

# Build and check generation 2 into $1. With CARP_FIXED_POINT_REUSE=1, a
# directory that already holds a passed check of this revision is kept instead:
# CI hands one job's generation 2 to the next. It is opt-in because a revision
# does not name uncommitted changes, so only a clean checkout may reuse.
fixed_point() {
  provenance="$1/bootstrap-provenance.txt"
  if [[ "${CARP_FIXED_POINT_REUSE:-0}" == "1" && -f "$provenance" \
    && -x "$1/metacarp-gen2" ]] \
    && grep -qx "source_revision=$(git -C "$repo_root" rev-parse HEAD)" \
      "$provenance"
  then
    printf 'fixed point: reusing the check in %s\n' "$1"
    return
  fi
  CARP_FIXED_POINT_OUT="$1" "$script_dir/check-fixed-point.sh"
}

run_phase() {
  (
    cd "$repo_root"
    run_style_checks
  )
  bootstrap
  # the phase suites run through generation 2, this source compiled by itself;
  # CARP_FIXED_POINT_OUT keeps it for a later group in the same job
  phase_work=${CARP_FIXED_POINT_OUT:-}
  if [[ -z "$phase_work" ]]; then
    phase_work=$(mktemp -d "${TMPDIR:-/tmp}/carp-phase.XXXXXX")
  fi
  fixed_point "$phase_work"
  CARP_REFERENCE="$phase_work/metacarp-gen2" CARP_PHASE_CORE="$core_dir" \
    "$script_dir/run-phase-suites.sh"
  if [[ -z "${CARP_FIXED_POINT_OUT:-}" ]]; then
    rm -rf "$phase_work"
  fi
}

run_self() {
  bootstrap
  cd "$repo_root"
  "$script_dir/run-carp-suite-self.sh"
  # Both checks want a generation-2 compiler; share one work directory so it
  # is built once. A caller-supplied CARP_FIXED_POINT_OUT is kept afterwards.
  self_work=${CARP_FIXED_POINT_OUT:-}
  if [[ -z "$self_work" ]]; then
    self_work=$(mktemp -d "${TMPDIR:-/tmp}/carp-self.XXXXXX")
    trap 'rm -rf "$self_work"' EXIT
  fi
  fixed_point "$self_work"
  CARP_FIXED_POINT_OUT="$self_work" "$script_dir/check-leaks.sh"
  if [[ -z "${CARP_FIXED_POINT_OUT:-}" ]]; then
    rm -rf "$self_work"
    trap - EXIT
  fi
  "$script_dir/diff-expansion.sh"
  "$script_dir/check-library-linkage.sh"
}

run_sanitize() {
  bootstrap
  cd "$repo_root"
  CARP_SELF_SANITIZE=1 "$script_dir/run-carp-suite-self.sh"
  # leaks fail a fixture through its own memory balance
  CARP_EXTRA_CFLAGS="${CARP_EXTRA_CFLAGS:-} -fsanitize=address -fno-omit-frame-pointer -O1" \
    ASAN_OPTIONS="${ASAN_OPTIONS:+$ASAN_OPTIONS:}abort_on_error=1:detect_leaks=0" \
    "$script_dir/check-llvm-memory.sh"
}

run_llvm() {
  bootstrap
  cd "$repo_root"
  # the backend's own tests resolve their fixtures relative to its directory
  (
    cd carp-llvm-backend
    "$compiler" -c "$core_dir" -x test/carp-llvm-backend.carp
    CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x test/carp-session-jit.carp
    CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x test/incremental-abi.carp
    CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x test/artifacts.carp
    CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x test/inspection-layout.carp
    CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x test/foreign-layout.carp
    CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x test/foreign-macros.carp
    CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x test/variadic-call.carp
    CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x test/local-function.carp
    CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x test/converted-call.carp
  )
  if CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -x carp-repl/test/native/browse.carp; then
    :
  else
    native_status=$?
    # Rebuild with symbols for a diagnostic replay, preserving the failing gate.
    if CARP_DIR="$core_dir" "$compiler" -c "$core_dir" -g -b -o out/repl-native-browse carp-repl/test/native/browse.carp; then
      if command -v gdb >/dev/null 2>&1; then
        CARP_DIR="$core_dir" gdb --batch -ex 'set pagination off' -ex run \
          -ex 'thread apply all bt' --args out/repl-native-browse || true
      fi
    fi
    exit "$native_status"
  fi
  "$compiler" -c "$core_dir" -x carp-repl/test/view-snapshot.carp
  "$compiler" -c "$core_dir" -x carp-views/test/views.carp
  "$script_dir/check-llvm-memory.sh"
}

case "$group" in
  bootstrap) bootstrap ;;
  stage) build_stage ;;
  phase) run_phase ;;
  self) run_self ;;
  sanitize) run_sanitize ;;
  llvm) run_llvm ;;
  all)
    run_phase
    run_self
    ;;
  *)
    printf 'usage: %s [bootstrap|stage|phase|self|sanitize|llvm|all]\n' "$0" >&2
    exit 2
    ;;
esac
