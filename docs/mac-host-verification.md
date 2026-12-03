# Mac host: what CI verified

History of the checks on hosted machines for the patch series in [`mac-host/`](../mac-host/),
moved here from its README on 4 December 2026. Most of it was written on 28 November 2026 for
the first nine patches, before the host ran on a real Mac. "M5" in this text means the test
Mac, which is an M4 Pro. The links to run numbers point to the repository the project lived in
until 2 December 2026.

- Results from the real Mac and Deck are in [`test-ledger.md`](test-ledger.md); the short
  summary is [`STATUS.md`](../STATUS.md).
- CI has run the whole series, patches 1 to 27 (workflow `deckwire mac-host`, branch `main`).
- The hosted runner is a VM with a paravirtual GPU. Its timings say nothing about a real Mac.

## Encoder smoke test and decode check on a Mac

The native checks CI runs. They take minutes, not the full build. From the patched Punktfunk
checkout:

```sh
cargo test -p pyrowave-metal-sys
cargo test -p pf-encode -p pf-capture --features pf-encode/pyrowave --lib pyrowave_metal \
  -- --ignored --test-threads=1 --nocapture
```

The second is the encoder smoke test. To also check the picture, set
`DECKWIRE_PYROWAVE_DUMP=/tmp/pw-dump` for it, then build and run the decode check against
upstream PyroWave's own Metal decoder (paths relative to this repository):

```sh
sh mac-host/ci/build-decode-check.sh .upstream/pyrowave /tmp/dc
/tmp/dc/decode_check /tmp/pw-dump 1280 800 30 35
/tmp/dc/decode_check --p010 /tmp/pw-dump/hdr 1280 800 30 35   # the HDR test's frames
/tmp/dc/decode_check --yuv444 /tmp/pw-dump/444 1280 800 30 30  # the 4:4:4 test's frames
```


## On a hosted macOS 26 runner (CI)

Workflow [`deckwire-mac-host.yml`](../.github/workflows/deckwire-mac-host.yml), runner
`macos-26`: macOS 26.7.2, "Apple M1 (Virtual)", 3 cores, Xcode 26.6 (Apple clang 21), Rust
1.96.0 from the pin's `rust-toolchain.toml`. Its GPU is an "Apple Paravirtual device": Metal
family Mac2 but not Apple7, compute `threadExecutionWidth` 32. Every row below passed in
[run 4](https://github.com/Nodman/macos-on-ios-public/actions/runs/46173271862) (all three
jobs green); runs 1–3 found the defects listed in the series table and the CI fixes.

| Check | Result |
|---|---|
| `apply.sh` under `/bin/sh` and under the real `/bin/bash` 3.2.57 | both apply; identical trees |
| `cargo build -vv -p pyrowave-metal-sys`: **first native compile and link of the Objective-C++** | passes with no change to `build.rs` or the vendored sources |
| `cargo test -p pyrowave-metal-sys`, plain and with `bitstream-oracle` | pass on macOS (the test binary links the compiled archive) |
| Smoke test **as shipped** | fails as expected on this GPU: `pyrowave-metal create the device: unsupported device (-5)`, a terminal encoder error, from upstream's Apple7 gate. CI checks that this is the reason |
| Smoke test **with the family gate relaxed** (`ci/relax-gpu-family.sh`, CI only; the 32-wide SIMD checks stay) | **passes**: device creation and all encode shaders compile on macOS 26's Metal compiler; 4 dense 1280×800 `420f` frames at 147 Mbit/s and 90 fps: 204 148, 204 100, 204 068 and 204 164 B against a 204 166 B budget, sequence 1, 2, 3, 4, colour bits 0x10 (left siting); then a datagram-chunked AU (1408-byte windows) with the next sequence |
| Decode of those 5 AUs with **upstream's Metal decoder** (`ci/decode_check`, PSNR against the test's input planes) | 5 of 5 decode completely. **Y 35.7–38.4 dB, Cb 62.4–63.4 dB, Cr 59.2–65.1 dB**; Cb and Cr against the swapped input planes 13.8 dB. Floors: 30 dB luma, 35 dB chroma. The luma pattern is an XOR texture, hard for a wavelet codec at 1.6 bit/pixel; the chroma ramps are smooth. A swapped, shifted or wrong plane would land near the 14 dB figure |
| `cargo fmt --all --check` | clean |
| `cargo test` pyrowave-metal-sys, pf-encode-core, pf-encode, pf-capture, with `pf-encode/pyrowave` | pass on macOS: 4, 39, 38 (13 ignored GPU tests, the smoke test among them) and 123 (1 ignored), including `pyrowave_is_offered_at_8_bit_420_only` |
| the same without `pyrowave` | pass: 4, 15, 34 (12 ignored), 123 (1 ignored) |
| `cargo clippy --all-targets -D warnings`, the same crates with and without `pyrowave`, natively | clean |
| `cargo clippy --all-targets -D warnings -p punktfunk-host -p punktfunk-encode-worker`, natively (no stubbed C now) | clean |
| `check-workflow-paths.py`, `check-writing.py` (base: the pin), `check-unsafe-hygiene.sh`, `check-crate-groups.py`, `check-host-layers.py` (each with `--self-test` where it has one); the audit job's vendor-row check | clean |
| THIRD-PARTY-NOTICES drift (after `cargo fetch`, which the generator's `--offline` metadata needs) | no drift |
| `cargo build --release --locked -p punktfunk-host` | passes (about 18 minutes on the 3-core VM, cold cache) |
| `build-payloads.sh` with the pinned bun 1.4.4 (web console, plugin runner) | passes |
| Menu bar UI (`swift build` of `packaging/macos/HostUI`, Swift 6.3.3) | failed at the pin (`System.swift:123`, see patch 8); passes with patch 8 |
| `bundle.sh -b target/release/punktfunk-host -i - -v 0.48.0 -o … -u <bun> -w <payloads>` | passes: "valid on disk, satisfies its Designated Requirement", `Signature=adhoc`, `flags=0x10002(adhoc,runtime)`; Gatekeeper rejects it, as expected for an un-notarised build. `punktfunk-host --version` from the bundle prints `punktfunk-host 0.48.0`. Uploaded as the artifact (about 59 MB) |
| `xcstringstool` | only in `Xcode_26.6.app/Contents/Developer/usr/bin`, not in `/Library/Developer/CommandLineTools`: a local build needs full Xcode |
| The runner image's privacy state | SIP disabled; the system and user TCC databases grant Screen Recording to `/bin/bash`, the hosted-compute agent and the provisioner, so a host started from a CI shell may capture. A real Mac grants nothing of this |
| **Loopback session** (`ci/loopback.sh`): the bundled host (family gate relaxed) as `punktfunk1-host --source virtual`, Punktfunk's `punktfunk-probe --codec pyrowave --mode 1280x800x60` on 127.0.0.1 for 20 s | **works end to end**: `video codec negotiated codec=PyroWave`; virtual display created (1280×800@60); ScreenCaptureKit's first frame `420f`, 1280×800, BT.709; `pyrowave-metal device created` in about 1.5 s, `encoder open … budget_kib=185` with `create_ms` about 0.9–1.0 s (VM); datagram-aligned packetization (1408-byte windows); first buffer tags matrix `ITU_R_709_2`, siting `Left`; 53–57 new frames a second from capture; **818 frames received by the probe, 0 mismatched** (148 MB); no `pyrowave-metal` warnings. **The received stream decodes** with upstream's Metal decoder after its 1408-byte windows are removed: the first 600 frames, none partial. The first frame's luma (`loopback.pyrowave.frame0.pgm` in the `loopback-logs` artifact) is the VM's 1280×800 desktop, menu bar, Dock and a system-audio permission prompt, sharp and in place. Chroma of the live stream was not compared against anything |

Every number here is from a VM. The encode sizes and PSNR describe the codec on that input,
not the M5. With `PUNKTFUNK_PERF=1` the loopback logged `encode command buffer: 2.4–2.7 ms per
iteration` and the probe a host-side capture-to-sent p50 of about 5.3 ms; on a paravirtual GPU
and 3 virtual cores these say nothing about the M5. The VM also reports "GPU pass timestamps
are not supported by this device", so the per-pass split is still to be measured on the Mac.

## On Linux (the development container)

The nine-patch series was applied with `apply.sh` to a fresh clone of the pin; the tree is
identical to the one the patches were exported from. Rust 1.96.0, x86_64.

| Check | Result |
|---|---|
| `cargo test -p pyrowave-metal-sys --features bitstream-oracle` | 3 passed |
| `cargo test -p pf-encode-core --features pyrowave` | 72 passed |
| `cargo test -p pf-encode --features pyrowave` | 103 passed, 23 ignored GPU tests |
| `cargo test -p pf-encode-core -p pf-encode` (no `pyrowave`) | pass; the PyroWave modules are compiled out |
| `cargo test -p punktfunk-core --lib discovery` (patch 9) | 17 passed, 4 of them new |
| `cargo clippy -D warnings --all-targets`, punktfunk-core, pyrowave-metal-sys, pf-encode-core, pf-encode with `pyrowave` (this compiles the Linux backend patch 5 touches, against a real pyrowave-sys) | clean |
| `cargo fmt --all --check`, `check-workflow-paths.py`, `check-writing.py`, `check-unsafe-hygiene.sh`, `check-crate-groups.py`, `check-host-layers.py` | clean |

Earlier, before CI existed, the series was also type-checked for `aarch64-apple-darwin` from
Linux with stubbed C, and `apply.sh` was tested in 17 failure and success scenarios under
`dash`, `bash --posix` and `bash` 5 (it is POSIX `sh`). CI now does the native builds.

**Not verified at the time (28 November 2026):** an Apple-family GPU, timing on real hardware,
the Deck's Vulkan decoder and client on this encoder's output. All three have since run on the
devices; see the ledger. Still not verified: that the committed MSL matches the `.comp` files
(regenerating it needs glslang and spirv-cross), and a Windows build of patch 5.

## When a stream fails: where to look in the code

Written before the first real session, as a list of likely failures. The ledger records none
of them on the test Mac. They stay here as pointers into the code.

- **The capture buffer refused at submit.** A `'420v'` buffer means capture did not get full
   range. A plane-size message from PyroWave (`Input surface plane …`) means ScreenCaptureKit's
   planes are padded or a different size than the session. Check `pf-capture/src/macos/mod.rs`
   and `plan.rs`, and the first-buffer log line. CI's loopback passed this point on the VM
   (`420f`, 1280×800, BT.709, siting Left), so a failure here is specific to the real display
   setup.
- **The first open fails or is slow.** Device creation compiles the decode shaders and the
   first encoder about nine more MSL sources, synchronously on the opening thread; the two log
   lines give the times. A compile failure shows as a `pyrowave-metal` warning naming the
   shader. CI compiled all of them on macOS 26's Metal compiler, but for a paravirtual GPU, not
   an Apple-family one. `PYROWAVE_PRECISION=2` selects the FP32 variants (run the binary from a
   terminal to set it).
- **Capture stalls after some frames, or memory grows:** IOSurfaces are not coming back to the
   capture pool. Suspect the autorelease pools in `pyrowave_metal.rs` and the buffers held in
   `InFlight` and `abandoned`.
- **A picture that is wrong (blocky, shifted, wrong colours) while the Deck reports no errors.**
   CI rules out swapped or misplaced planes in the encoder glue (decode PSNR, above). Left:
   ScreenCaptureKit's buffers themselves, and the colour path on the Deck. Dump a capture
   buffer and run `ci/decode_check` on it, or run upstream's round trip
   (`phase0/test4-pyrowave`) on the same frames, to tell encoder, glue and Deck apart. Soft
   or shifted colour edges point at chroma siting: compare the first-buffer siting tag with
   the "left" the stream signals.
