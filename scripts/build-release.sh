#!/usr/bin/env bash
# Build the release archives of the self-built compiler for this host.
#
#   build-release.sh [version]
#
# There are two archives. The full one, metacarp-<version>-<os>-<arch>.tar.gz,
# ships metacarp, the compiler of main.carp: both backends, the REPL and the
# language server. It runs only where the LLVM it was built against and
# libedit are installed, and its provenance file names that LLVM. The partial
# one, carp-compiler-<version>-<os>-<arch>.tar.gz, ships the compiler of
# bootstrap.carp, which has the C backend only and so runs without libLLVM.
#
# Each compiler is built the way run-assurance.sh builds it (from a seed,
# CARP_SEED_COMPILER, falling back to the reference), then the fixed-point
# check builds its generation 2 and requires it to reproduce its own C. An
# archive holds that generation-2 binary, the Carp core it was built against
# (so `-c core` works out of the box), and the provenance file the check
# writes. With a version argument, each binary's --version must match it.
#
# The archives land in CARP_RELEASE_OUT (default out/release).
set -euo pipefail

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
carp_root=${CARP_ROOT:-${CARP_DIR:-"$repo_root/../../carp"}}
core_dir=${CARP_CORE_DIR:-"$carp_root/core"}
release_out=${CARP_RELEASE_OUT:-"$repo_root/out/release"}
expected_version=${1:-}

if [[ ! -d "$core_dir" ]]; then
  printf 'Carp core not found: %s\n' "$core_dir" >&2
  exit 2
fi

if [[ "$(uname -s)" == "Linux" ]]; then
  ulimit -s 524288
fi

os=$(uname -s | tr '[:upper:]' '[:lower:]')
arch=$(uname -m)
if [[ "$arch" == "arm64" ]]; then
  arch=aarch64
fi

# the LLVM that metacarp links, found as LLVM.setup finds it
if [[ "$os" == "darwin" ]]; then
  llvm_version=$("$(brew --prefix llvm)/bin/llvm-config" --version)
else
  llvm_version=$(llvm-config --version)
fi

work_dir=$(mktemp -d "${TMPDIR:-/tmp}/carp-release.XXXXXX")
trap 'rm -rf "$work_dir"' EXIT

# Stage one archive in $work_dir/<archive>-<version>-<os>-<arch> and leave its
# path in $stage: the generation-2 compiler $2 as bin/<archive>, the core, and
# the provenance of the fixed-point check in $3 followed by the lines in $4.
stage_archive() {
  local archive=$1 compiler=$2 fixed_point=$3 provenance=$4 version
  version=$("$compiler" --version | awk '{ print $2 }')
  if [[ -n "$expected_version" && "$version" != "$expected_version" ]]; then
    printf '%s reports version %s, release is %s\n' \
      "$archive" "$version" "$expected_version" >&2
    exit 1
  fi
  stage="$work_dir/$archive-$version-$os-$arch"
  mkdir -p "$stage/bin"
  install -m 755 "$compiler" "$stage/bin/$archive"
  cp -R "$core_dir" "$stage/core"
  if [[ -f "$carp_root/LICENSE" ]]; then
    cp "$carp_root/LICENSE" "$stage/core/LICENSE"
  fi
  cp "$repo_root/README.md" "$repo_root/LICENSE" "$stage/"
  {
    cat "$fixed_point/bootstrap-provenance.txt"
    printf 'core_revision=%s\n' \
      "$(git -C "$carp_root" rev-parse HEAD 2>/dev/null || printf unknown)"
    printf '%s' "$provenance"
  } | sed "s|^core_dir=.*|core_dir=core|" >"$stage/PROVENANCE"
}

pack_archive() {
  mkdir -p "$release_out"
  tar -czf "$release_out/${stage##*/}.tar.gz" -C "$work_dir" "${stage##*/}"
  printf 'release archive: %s\n' "$release_out/${stage##*/}.tar.gz"
}

cd "$repo_root"
"$script_dir/run-assurance.sh" bootstrap
CARP_FIXED_POINT_OUT="$work_dir/full" "$script_dir/check-fixed-point.sh"
stage_archive metacarp "$work_dir/full/metacarp-gen2" "$work_dir/full" \
  "llvm_version=$llvm_version"$'\n'

# the packaged binary must work against the packaged core, not the build
# tree's, in each of its parts: both backends, the REPL and the language
# server.
(
  cd "$work_dir"
  "$stage/bin/metacarp" -x -c "$stage/core" "$repo_root/examples/squares.carp"
  "$stage/bin/metacarp" --emit llvm -x -c "$stage/core" \
    "$repo_root/examples/squares.carp"
  answer=$(printf '(Int.+ 20 22)\n:q\n' \
    | METACARP_HISTORY='' "$stage/bin/metacarp" repl --core "$stage/core")
  if [[ "$answer" != *42* ]]; then
    printf 'the packaged REPL answered: %s\n' "$answer" >&2
    exit 1
  fi
  python3 "$repo_root/carp-lsp/test/lsp.py" "$stage/bin/metacarp" \
    "$stage/core" -k test_hover_shows_the_type_of_a_core_function
)
pack_archive

"$script_dir/run-assurance.sh" stage
CARP_COMPILER="$repo_root/out/metacarp-bootstrap" \
  CARP_FIXED_POINT_ENTRY=bootstrap.carp \
  CARP_FIXED_POINT_NAME=metacarp-bootstrap \
  CARP_FIXED_POINT_OUT="$work_dir/partial" "$script_dir/check-fixed-point.sh"
stage_archive carp-compiler "$work_dir/partial/metacarp-bootstrap-gen2" \
  "$work_dir/partial" ''
(cd "$work_dir" && "$stage/bin/carp-compiler" -x -c "$stage/core" \
  "$repo_root/examples/squares.carp")
pack_archive
