# Mac host: encoder design notes

Developer notes for the patch series in [`mac-host/`](../mac-host/), moved here from its README
on 4 December 2026. Written on 28 November 2026 from reading the sources, before the encoder
ran on a real Mac, and extended as patches 11 to 14 were added. "M5" in this text means the test
Mac, which is an M4 Pro.

What happened since: the Deck decodes the stream (file decode on the Deck's GPU and live
sessions, 1 December 2026), and the encoder costs about 1 ms of GPU time per frame on the test
Mac. Results are in [`test-ledger.md`](test-ledger.md).

## Can the Deck decode it?

Yes, as far as reading the source can tell. The parts are:

- **Same codec version.** Punktfunk's vendored Vulkan PyroWave is upstream `a32b05e`
  (`crates/codec/pyrowave-sys/vendor/pyrowave/PUNKTFUNK-VENDOR.txt`, line 3). That is the
  same commit as the Metal port. The bitstream was frozen as v1 on 2026-10-03
  (`bitstream/bitstream.md`, lines 1–7). Upstream generates the Metal shaders from the same
  `shaders/*.comp` files the Vulkan encoder compiles (`metal/shaders/transpile.sh`).
- **Same header and block format.** `BitstreamHeader`, `BitstreamSequenceHeader`,
  `BitstreamPacket`, `SequenceCountMask`, the decomposition constants and the quantizer code
  functions are the same in `metal/pyrowave_bitstream.hpp` (lines 22–107) and the vendored
  `pyrowave_common.hpp` (lines 20–145). The structs are identical after whitespace is
  normalised; the quantizer functions do the same arithmetic and differ only in formatting.
  The Metal `packetize` and the vendored Vulkan `Encoder::Impl::packetize`
  (`pyrowave_encoder.cpp`, lines 1095–1163) build the sequence header the same way: size,
  sequence, `total_blocks`, chroma, and zeroed colour bits. They use the same block order
  and split rule. The Metal one is the code the oracle tests run.
- **Same wire framing outside the codec.** This is Punktfunk's own layer: dense mode (one
  packet per frame) or datagram-aligned windows, and left chroma siting stamped into the
  colour byte. The Mac backend produces it with the same `pyrowave_wire` code as Linux. The
  packetize step is literally shared (patch 4, plus patch 5 for Linux and Windows).
- **Colour.** The Metal header always signals full range, BT.709 and centre siting. The Deck
  client ignores the header's colour bits and uses the negotiated `Welcome::color`
  (`pf-client-video/src/video_pyrowave.rs`, lines 9–10 and 694). Punktfunk always negotiates
  full range for PyroWave (`session_plan.rs`, `full_range()`). That makes macOS capture
  request `420f`, 8-bit 4:2:0 at full range under the BT.709 matrix (`pf-capture/src/macos/plan.rs`,
  `request()`); HDR, `xf20` (patch 11). The backend refuses any other buffer. ScreenCaptureKit's chroma siting is not
  documented; the backend logs the first buffer's matrix and siting tags so it can be checked.
  On CI's VM (macOS 26.7.2) the first buffer was `420f`, matrix `ITU_R_709_2`, siting `Left`:
  what the stream signals.
- **Sequence counter.** Linux needs Punktfunk patch 0007 because it alternates two encoder
  handles. The Mac backend uses one handle and never rebuilds it, so the counter advances by
  exactly 1 per encode. On `reset()` it keeps the handle on purpose: a new handle restarts the
  counter, and the decoder then drops frames until the count passes its last-seen value.

**Patch 2 is a guard, not a fix.** Of Punktfunk's 11 listed local patches, only 0002 touches
encoder output. It clamps the per-block rate saving in `analyze_rate_control` to the 16 bits
an `RDOperation` packs. The Metal shader has the same code without the clamp, and patch 2
adds it at the same point. At `a32b05e` the clamp never changes a value, for two reasons:

- **The saving is bounded.** `payload_cost` is a `ushort` per 8×8 block, so a 32×32 block's
  rate cost is at most `(16·(65535+24)+64+31)>>5 = 32 782` words. A saving can therefore
  exceed 65535 only if the subtraction `cost[i−1] − cost[i]` wraps.
- **It never wraps.** In `wavelet_quant`, each 8×8 block's cost never rises with the quant
  level:
  - Its significant coefficients can only fall.
  - Its quality planes shrink while the shifted plane code stays the same.
  - The step from one quality plane to none also lowers it.
  - The `+24`, `+64` and `>>5` steps keep that order.

So the patch is a cheap guard that keeps the Metal and Vulkan rate control identical, should
upstream change either property. It is not a demonstrated overrun.

The other patches do not apply to the Mac encoder:

- 0001 (4:4:4 buffer size): carried as local patch 0002 since patch 12 (see the series table).
- 0005, 0009, 0013: Vulkan devices and loaders.
- 0007: sequence counter for two handles; not needed with one.
- 0008, 0011, 0012, 0014, 0015: decoder only.
- 0010: plane-view caching. The Mac equivalent would be caching the IOSurface textures; it is
  a speed change, not a correctness one.

(`PUNKTFUNK-VENDOR.txt` lists 11 patches, but `patches/` also holds
`0013-confirm-one-import.patch`.)

## Design decisions

- **One frame in flight.** The Metal encoder object has one set of scratch buffers, and the
  next encode overwrites the previous result. `submit` first packetizes the frame before it,
  then commits. `poll` waits for the GPU, packetizes and builds the access unit. The host
  calls `poll` right after `submit` (`native/stream/encode.rs`, `drain_ready`), so this
  matches the Linux default depth of 1. Overlapping two frames would need two handles and a
  Metal version of Punktfunk patch 0007. That is not done.
- **One PyroWave device per process, never destroyed.** Creating a device compiles shaders.
  The header says to share one, and encoders must not outlive it. A failed creation is kept,
  because it fails the same way every time. The device is created on the first PyroWave
  session, not when the host starts; both steps log how long they took.
- **Every call into PyroWave runs inside an `objc2` autorelease pool.** The encode thread has
  no pool of its own. Metal's `commandBuffer` and encoder factories return autoreleased
  objects, which would otherwise pile up and hold every frame's IOSurface.
- **Capture buffers are held while the GPU may read them.** A frame's `CVPixelBuffer` is held
  until the frame is packetized. A frame that `reset()` forfeits is held until the next
  packetize, which waits on the queue that runs it. `Drop` waits for an encode still in flight
  before releasing its buffer.
- **Refused modes (terminal errors).** 10-bit 4:4:4, 10-bit SDR, 8-bit HDR, studio range, odd
  sizes, and sizes past the 16-bit RDO block index are refused at `open`. Buffers that are not
  the session's own (`420f`; `xf20` in HDR; `BGRA` at 4:4:4) are refused at `submit`.
  Negotiation never offers these modes anyway: a 10-bit session on macOS stays 4:2:0, macOS has
  no 10-bit SDR source, and the backend's refusal is a second check. A buffer whose size differs from the session's is a
  plain error, as on Linux.
- **No cropping, scaling or cursor blending** (`EncoderCaps::default()`). When a mirrored head
  is framed, the host falls back to the captured size. ScreenCaptureKit draws the pointer.
- **Advertised when built with `pyrowave` on Apple silicon**, without probing the GPU, as
  Linux and Windows do. Every Apple silicon GPU meets the encoder's needs (Apple7 or later,
  32-wide SIMD groups). On an unexpected GPU the open fails cleanly: on CI's paravirtual GPU
  it fails with `unsupported device (-5)` as a terminal encoder error.
- **`applied_bitrate_bps` returns `None`, as the Linux PyroWave backend does.** The host then
  keeps the rate it asked for. Two facts make any other answer useless or harmful:
  - The host caps the read-back at its own request (`applied_budget_kbps` in
    `native/bitrate.rs`), so the 64 KiB-per-frame floor could never show.
  - The budget's integer division made the read-back up to `8·fps` bit/s short. The host read
    that as a short apply and sent `EncoderLimit` to the client.
- **`PUNKTFUNK_PERF=1`** logs PyroWave's GPU time per pass every 2 s. Use it for the timing
  measurement on the M5.
- **Build flags.** `build.rs` always uses release flags (`-O2`, `NDEBUG`), like pyrowave-sys.
  All three sources compile as Objective-C++ (`-x objective-c++ -fobjc-arc -std=c++14`);
  upstream's CMake compiles the `.cpp` file as plain C++. CoreGraphics is linked so
  `MTLCreateSystemDefaultDevice` finds the GPU in a test binary that has no ScreenCaptureKit.
  These flags compiled and linked unchanged on Xcode 26.6 (Apple clang 21).

Known and left as is:
- **The packet queries wait with no timeout.** They call Metal's `waitUntilCompleted`; Linux
  bounds its fence wait at 5 s. A hung command buffer ends only when Metal's own GPU watchdog
  fails it. Adding a timeout needs an upstream API change.
- **No warm-up at host start.** The first PyroWave session pays for the shader compiles.

