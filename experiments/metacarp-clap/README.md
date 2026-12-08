# metacarp clap

this is a deliberately small programmable audio effect. the ui is one carp
function, a compile button, and compiler status. the initial function is an
identity effect:

```clojure
(sig process (Fn [Float] Float))
(defn process [x]
  x)
```

change the body to `(Float.* x 0.5f)` and press compile. a failed compilation
leaves the last successful function active.

this is an unsupported experiment, not a security boundary. submitted carp is
compiled to unsandboxed native code and executed inside the daw process. use
trusted code only: unsafe or invalid programs can crash the host, corrupt its
state, or access anything available to the host process.

## architecture

the plugin shell is primarily carp. `engine.carp` owns the warm
`CompilerSession`, the persistent llvm `JitSession`, diagnostics, and compile
timing. each edit is a transient cell compiled against that shared context.
metacarp gives each cell a native symbol namespace, so a new `process` can be
published without unloading an older implementation.

`shell.m` is the platform boundary. it implements the clap abi and a plain
cocoa `NSTextView`, runs compilation on a worker thread, and stores the active
`float (*)(float)` in an atomic. the audio callback loads that pointer once at
the start of a block and calls it for each sample. it does not compile,
allocate, lock, log, perform i/o, wait, or unload code.

clap was chosen because its official c abi is enough for this experiment and
does not require a plugin framework. the build pins the official clap 1.2.10
headers. cocoa is the only platform ui implemented in this slice.

## build

requirements are macos, carp on `PATH`, clang, git, and homebrew llvm at
`/opt/homebrew/opt/llvm`. from the repository root:

```sh
./experiments/metacarp-clap/build.sh
```

the result is:

```text
experiments/metacarp-clap/out/Metacarp.clap
```

the bundle includes the carp core sources because a metacarp session needs
them while the plugin is running.

## test without a daw

the metacarp jit test covers identity, gain, failed compilation, repeated
replacement, and old-generation lifetime:

```sh
carp -b --optimize carp-llvm-backend/test/carp-session-jit.carp
./out/Untitled
```

the small clap host checks discovery, construction, activation, identity audio,
and destruction:

```sh
clang -I experiments/metacarp-clap/.deps/clap/include \
  experiments/metacarp-clap/smoke-host.c \
  -o experiments/metacarp-clap/out/smoke-host
./experiments/metacarp-clap/out/smoke-host \
  experiments/metacarp-clap/out/Metacarp.clap/Contents/MacOS/Metacarp
```

## load in reaper

copy `Metacarp.clap` to `~/Library/Audio/Plug-Ins/CLAP/`, start a
[current reaper](https://www.reaper.fm/) installation, and insert metacarp from
the track fx browser as a stereo audio effect. if it is not listed, use
reaper's preferences > plug-ins rescan action. open the plugin editor, change
the function, and press compile. playback does not need to stop.

on the development machine, the bundle smoke test measured 806.2 ms for the
cold identity compilation, 63.3 ms for the warm gain replacement, and 3.49 ns
per scalar jit call. the numbers are printed on every smoke run rather than
treated as stable benchmarks.

## prototype compromises

- the user abi is only `(Fn [Float] Float)`. an indirect call occurs per sample.
- the native ui is macos-only and compilation is button-triggered.
- plugin project state is not saved yet.
- successful native generations remain resident until the plugin instance is
  destroyed. this is safe for realtime replacement but grows memory over a
  long editing session.
- compiler work is serialized across plugin instances because some metacarp
  caches are process-global.
- scratch files are left in `/tmp` for inspection.

## next steps

- add a block abi after measuring the scalar call overhead.
- add clap state for the source buffer.
- replace permanent generation retention with epoch-based retirement.
- add optional debounced compilation and cmd+enter.
- design explicit state allocation and migration for stateful dsp.

persistent dsp state can later live beside the function address in an
immutable generation object. a new generation would create its state off the
audio thread; explicit user hooks could migrate state before the same atomic
block-boundary swap.
