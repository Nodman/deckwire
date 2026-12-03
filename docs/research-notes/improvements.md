# What can still be made better (2 December 2026)

> Written on 2 December 2026, before the items were tried. Since then: 1 is in use on the test Deck, 2 is built (large packets, burst delivery), 3 made no difference, 7 is host patch 18. Results: [`test-ledger.md`](../test-ledger.md).

Research only. Nothing was changed or run on the Mac or the Deck.

- Start state: cable, 4:4:4 SDR, 599 Mbit/s, loss 0.00%, end-to-end 26.5 ms p50 = host 9.7 + network 2.4
  + decode 1.5 + display 13.0 (pace 8.3 + latch 1.3 + os floor 3.3). From the lead's overlay readings
  and `STATUS.md` ("Quality override in Game Mode").
- `pf:` = the Punktfunk tree with our patches 1 to 17 applied (pin `4fb9261`). Line numbers are from
  that tree.
- Tags: **[source]** read in code. **[measured]** from `STATUS.md` or from the Mac's host log
  (`~/.config/punktfunk/logs/host.log`, 4:4:4 session of 1 December 19:54 to 21:12, `PUNKTFUNK_PERF=1`).
  **[guess]** my reasoning, not checked.
- Two different things are called "pace". **Host pace** (host line, 4.2 ms) = time to put one frame
  on the wire. **Client pace** (display line, 8.3 ms) = a hold the client adds before present.

## Ranked list

| # | Item | Expected gain | Cost | Risk | Test in one line |
|---|---|---|---|---|---|
| 1 | Client: turn off the slot hold (`PUNKTFUNK_VRR_PACE=0`) | 0 to 8 ms end-to-end, depends on phase; about 4 ms [guess] | setting (Flatpak env) | judder when the two clocks drift across the latch | 5 min A/B: overlay e2e p50/p95, presented, judder in a slow pan |
| 2 | Jumbo frames on the cable (MTU 9000 both ends) + `PUNKTFUNK_DELIVERY=burst` | host pace 4.2 → about 1 to 1.5 ms; e2e −2 to −3 ms [guess from measured per-packet cost] | small patch (Deck plugin) + Mac setting | medium: macOS NCM driver may refuse; wrong MTU = video loss | `perf` line: `pace_us_p50` ≤ 2000 and `sealed_pkts` about 1/6, loss 0.00% |
| 3 | macOS Game Mode off (or the game windowed) in busy 4:4:4 scenes | busy `new_fps` 71–79 → ≥ 86 if Game Mode is the cause; unknown | setting | The game's own fps may drop | same busy scene, 2 min each: `wait_us` p50/p99, `new_fps` |
| 4 | The game's own frame queue: Low Latency Mode, triple buffering off, fps cap 90 | 0 to 11 ms input-to-photon (one game frame) [guess] | setting (in game) | low | 240 fps phone video, 10 jumps each, frames from press to motion |
| 5 | Tearing: client `vsync: false` + SteamOS "Allow Tearing" | 3 to 8 ms [guess] | setting | a visible tear line rolling slowly | overlay e2e and display split; owner looks for the tear |
| 6 | Steam Input trackpad smoothing off in the Deck layout | unknown | setting | low | same phone-video test with a fast trackpad flick |
| 7 | Missed click: one debug line where the host swallows a press | diagnosis only | tiny patch | none | next missed click: log shows which drop point fired |
| 8 | Deck audio quantum (PipeWire) | 0 to 15 ms audio only [guess] | setting (runtime) | crackle | `pw-top` QUANT for the client node; buffer and a/v before and after |
| 9 | `PUNKTFUNK_PYROWAVE_BPP=3` at 4:4:4 (trade quality for delay) | host pace −1 ms [measured cost per packet] | setting | softer picture | blind A/B by the owner, `pace_us_p50` |

**Do first:** 1 (one env var, biggest possible gain), 2 (the only big host-side win; start with the
read-only checks), 3 (one click, may remove the busy-scene drops).

---

## 1. Client slot hold (the 8.3 ms "pace")

- **Today [source]:**
  - PyroWave forces the latency mode; `present_priority` and `smooth_buffer` are ignored
    (`pf:crates/client/pf-presenter/src/run/pace.rs:377-398`).
  - Latency mode runs as `GridLatency` when on-glass stamps exist and `vrr_pace` is on
    (`pf:crates/client/pf-presenter/src/present_pace.rs:617-624`).
  - Each frame gets a due time (source pts + offset + cushion, `pf:crates/core/punktfunk-core/src/phase.rs:151-157`).
    It is aimed at the first latch at least a lead after that, and goes out a lead before the latch.
    Lead = half a period + a margin that grows 0.5 ms per bad window, up to 8 ms
    (`pf:crates/client/pf-presenter/src/slot_pick.rs:13-15,46-89`).
  - Client pace = present call − decode done (`pf:crates/core/punktfunk-core/src/hud.rs:1004,1013`).
    So 8.3 ms is a deliberate wait, not a queue and not a vblank wait (MAILBOX does not block).
  - Purpose: the present sits at one phase of the panel grid, so a frame never lands on gamescope's
    deadline as a coin toss.
- **Change:** on the Deck, `flatpak override --user --env=PUNKTFUNK_VRR_PACE=0 io.unom.punktfunk`.
  Undo: `flatpak override --user --unset-env=PUNKTFUNK_VRR_PACE io.unom.punktfunk`.
  - Knob: `pf:crates/client/pf-presenter/src/knobs.rs:65-67,104`.
  - Not `PUNKTFUNK_PRESENTER=arrival`: the docs say it bypasses pacing, the code keeps the hold
    (`pf:crates/client/pf-presenter/src/run/shell.rs:128-134`, `run/stream.rs:81`) [source].
  - Not `PUNKTFUNK_PRESENT_TIMING=0`: same effect on the hold, but the overlay loses the display split.
- **Why the gain is uncertain [guess]:** without the hold the frame waits for gamescope's next latch
  anyway. Mac and Deck run at almost the same rate, so that phase stays put for a long time and drifts
  slowly. Gain is large when frames arrive just after a latch, small when just before. When the phase
  drifts across the deadline, frames alternate between hit and miss: judder for some seconds.
- **Test:** the game, same spot, 5 min with and 5 min without. Read the overlay every 30 s.
  - Pass: e2e p50 down ≥ 2 ms, presented ≥ 89, `unshown`/`replaced` in the "present:" line not
    rising, owner sees no new judder in a slow camera pan.
  - Drop if: judder episodes appear, or e2e falls < 1 ms.

## 2. Jumbo frames on the cable, with the send shape pinned

- **Today [measured, host log]:** at 4:4:4, 590 Mbit/s, one frame is about 819 KB in **564 packets**
  of 1408 bytes. The send thread spends **7.0 to 8.8 µs per packet inside the socket call**
  (`sock_ns_pp`), 730 to 860 ms of every 2 s window. Host pace p50 is 3.9 to 4.3 ms: that is this
  socket time, not pacing. Sealing costs 0.25 µs and FEC 0.011 µs per packet.
- **Today [source]:**
  - On macOS the socket already batches 32 packets per `sendmsg_x` (quinn-udp `fast-apple-datapath`,
    `pf:crates/core/punktfunk-core/Cargo.toml:111`; `send_gso`, `pf:crates/core/punktfunk-core/src/transport/shared.rs:945`).
    So the cost is per packet in the kernel and NCM driver, not syscalls. Only fewer packets help.
  - Jumbo exists already: if the adapter MTU toward the peer is above 1500, both ends grow to it
    (`jumbo_wire_mtu`, `pf:crates/core/punktfunk-core/src/config.rs:620,641`; macOS reads it with
    `SIOCGIFMTU`, `transport/ifinfo.rs`). Receive ceiling is 9216 bytes (`packet/header.rs:69`).
  - PyroWave pins the shard size per session; jumbo applies from the **next** session after a live
    proof (`pf:crates/host/punktfunk-host/src/native/wire_mtu.rs:10-13`).
  - Our Deck gadget sets no MTU: only `dev_addr`, `host_addr` (`deck-plugin/py_modules/sdcd/gadget.py`).
- **Why the send shape must be pinned [source + measured]:**
  - Send rate `R = min(max(3 × bitrate, 0.9 L), cap)` (`pf:crates/host/punktfunk-host/src/send_pacing.rs:263,280`).
  - When the client has not measured the link, L stays at the 800 Mbit/s floor, R = 3 × 599 = 1.8 Gbit/s
    with no cap. The socket is slower than that, so the clock never waits: **`immediate_frames`**.
    That is the 4:4:4 session (`link_mbps=800` in its `link health` lines).
  - When the client reports a measured L (1.16 to 1.23 Gbit/s seen), the cap is L and the clock holds
    frames: **`paced_frames`**, host pace p50 3.5 to 7.3 ms for the smaller 4:2:0 frames (330 to 420
    Mbit/s) earlier that evening.
  - So "immediate" is not a fault; it is the faster case here. With jumbo the socket gets faster, and a
    measured L of 1.2 Gbit/s would cap a frame at 5.5 ms again.
  - `PUNKTFUNK_DELIVERY=burst` turns the clock off (`send_pacing.rs:64-139`). The 4:4:4 session ran
    the same way by accident, with loss 0.00% [measured].
- **Change, in steps:**
  1. Read-only, cable up: Mac `networksetup -listValidMTURange <cable interface>`; Deck
     `ip -d link show usb0` (look at `maxmtu`), `ls /sys/kernel/config/usb_gadget/*/functions/ncm.usb0/`
     (is there `max_segment_size`?). If the Mac's range ends at 1500, stop here.
  2. Trial by hand: Deck, before bind, `max_segment_size` = 9014 (if present), then
     `ip link set usb0 mtu 9000`; Mac `sudo ifconfig <cable interface> mtu 9000`. Host `host.env`:
     `PUNKTFUNK_DELIVERY=burst`. Start two sessions.
  3. Only if it passes: the plugin sets both values (small patch); find out whether macOS takes the
     MTU from the gadget by itself or needs a root step each plug [unknown].
- **Test:** host log of session 2.
  - Pass: `pyrowave-metal: datagram-aligned packetization on … shard_payload=` above 8000;
    `sealed_pkts` per 2 s about 17 000 instead of 102 000; `pace_us_p50` ≤ 2000 at 4:4:4;
    `link health` loss 0.00%, `send_dropped_total=0`; overlay host and network parts both lower.
  - Drop if: MTU cannot go above 1500 on the Mac, any loss, or `sock_ns` per frame does not fall.
  - `PUNKTFUNK_DELIVERY=burst` alone, without jumbo: gain is 0 today and about 1.5 ms in sessions
    where the client measures its link. Keep it only if loss stays 0.00%.
- **Side note [measured]:** some windows show `pace_us_p99` of 11 to 12 ms (others 4.5 ms). Cause not
  known; a kernel queue on the NCM side is my guess. Jumbo may also cut this.

## 3. macOS Game Mode and Mac GPU contention

- **Today [measured, STATUS]:** at 4:4:4 the encode waits behind the game in the GPU queue: `wait_us`
  p50 2–5 ms calm, 7–8 ms busy, p99 16 ms busy; `new_fps` then 71–79. Our own GPU work is 0.9–1.4 ms.
  No public Metal priority API. Game Mode gives a full-screen game GPU priority; never tested off.
- **Existing machinery [source]:** `cadence_degraded` flips when encode falls behind
  (`pf:crates/host/punktfunk-host/src/native/stream/encode.rs:112,810`); it fired 5 times on
  1 December [measured, log "encode behind cadence"]. For PyroWave it only refuses bitrate climbs
  (`native/control/rate.rs:62`).
- **Change:** setting only. With the game full screen on the virtual display, use the Game Mode menu bar
  item, "Turn Off Game Mode". Variant B: The game windowed. Variant C: one graphics-quality step lower in the game.
- **Test:** the same busy scene (a capital city at a busy hour), 2 min per variant. Host log
  (`RUST_LOG=info,pf_encode=debug` is already set): `wait_us` p50/p99, `new_fps`; the game's fps counter.
  - Pass: busy `new_fps` ≥ 86 and `wait_us` p99 < 11 ms, the game ≥ 80 fps.
  - Drop if: `wait_us` changes < 1 ms, or the game's fps falls more than the stream gains.
- **Adaptive fallback to 4:2:0: not worth it.** Bitrate hardly changes our GPU time (STATUS bench),
  and chroma is fixed in the Welcome, so a switch means a new session. The owner did not notice the
  drops.

## 4. The game's own frame queue (outside the overlay's numbers)

- **Today:** the overlay starts at capture. Frames the game holds before macOS composites them are not
  counted. Not read in any source; the game is closed.
- **Change [guess]:** in the game Graphics: Low Latency Mode = Built-in, Triple Buffering off, Max
  Foreground FPS = 90, V-Sync on (the display is 90 Hz; tearing cannot reach the capture anyway).
- **Test:** phone in 240 fps slow motion, filming the Deck. Press jump 10 times per setting; count video
  frames from the press to the first motion. Pass: median ≥ 3 phone frames (12 ms) lower. Drop if no change.

## 5. Tearing in Game Mode

- **Today [source]:** `vsync` (default true) picks MAILBOX first; `vsync: false` asks for IMMEDIATE
  first (`pf:crates/client/pf-presenter/src/vk/setup.rs:1887-1914`). The client has no gamescope tearing
  code; gamescope decides. Settings file:
  `~/.var/app/io.unom.punktfunk/config/punktfunk/client-gtk-settings.json`.
- **Change:** `"vsync": false` in that file (or a preset), plus SteamOS performance menu "Allow Tearing".
- **Test:** client log "surface present modes" must list IMMEDIATE; overlay e2e and os floor.
  - Pass: e2e −3 ms or more and the owner accepts the tear line.
  - Drop if: IMMEDIATE not offered, or the tear line is visible in normal play (likely: two clocks
    at almost the same rate make a slow rolling tear) [guess].
- Try only after item 1; they overlap.

## 6. Mouse and pad input delay

- **Today [source]:**
  - Mouse: SDL relative mode; motion summed and sent once per presenter loop pass, and the loop wakes on
    every SDL event, so no added wait (`pf:crates/client/pf-presenter/src/run/mod.rs:567-601`).
    Motion goes as QUIC datagrams; button down/up go on the reliable control stream, because the host
    always offers `HOST_CAP2_INPUT_EDGES` (`client/pump/input_task.rs:58-79`,
    `native/handshake.rs:1547-1549`).
  - Host: two thread hops; only adjacent moves are merged (`pf:crates/host/pf-inject/src/inject/service.rs:247-298`);
    posted with `CGEvent` at the HID tap (`inject/macos/cgevent.rs:189-194`).
  - Pad: one snapshot per change, no timer; a button change is re-sent at +4 and +16 ms; written to
    `IOHIDUserDevice` on the input thread without a hop. The 250 Hz is the pad's sensor rate, not a
    setting (`input_task.rs:166-235`, `inject/macos/hid_user_device.rs:213-228`).
  - Nothing in code batches input. Honest answer: leave the code.
- **Change [guess]:** in the Deck's Steam Input layout for the client, trackpad "As Mouse": smoothing
  off, haptics as liked.
- **Test:** as item 4, with a fast trackpad flick instead of jump. Pass: ≥ 1 game frame lower.

## 7. The missed click

- **Where a click can be lost [source]:**
  - C1, client: capture was released (focus loss, Steam overlay, a popup); the next left click only
    re-engages capture and is not sent (`pf:crates/client/pf-presenter/src/run/events.rs:118-124,234-265`).
    Most likely in Game Mode.
  - H5, host: the planner drops a down for a button it thinks is held (`pf:crates/host/pf-inject/src/inject/macos/cgevent_plan.rs:423`,
    `inject/held.rs:24`). One lost up earlier makes the next down vanish. No log.
  - H2: input queue full (1024): a button down drops at once (`native/control/mod.rs:1060-1076`); counted in `input_dropped`.
  - H3: injector in its 2 s reopen backoff (`inject/service.rs:112-143`). Logged as a warning.
- **Change:** tiny host patch: one `tracing::debug!` at `cgevent_plan.rs:423` when a press is swallowed,
  then `RUST_LOG=info,pf_encode=debug,pf_inject=debug`.
- **Test:** none until it happens again. Then read, at that time: client log "focus lost — input released"
  / "focus gained"; host log for the new line, "inject failed" or "injection unavailable"; `input_dropped`
  in the session end event. Pass = one of them names the cause. Drop the patch if no click is missed in a week.

## 8. Audio

- **Today:** host sends Opus, 5 ms frames, 512 kbit/s, redundancy on [measured, host log]. "Audio
  buffer" is the client's ring depth; "a/v +33 ms" means audio plays 33 ms after the video. Audio never
  delays video; sync only asks for a shallower or deeper ring (`pf:crates/core/punktfunk-core/src/audio/sync.rs:95-107`).
  Linux base 15 ms, 10 ms deadband (`audio/jitter.rs:31-37`, `sync.rs:82`). No user setting [source].
- **Change [guess]:** the device part may be the PipeWire quantum in Game Mode. Check first with
  `pw-top` during a stream (QUANT of the client node). If 1024 (21 ms): runtime only,
  `pw-metadata -n settings 0 clock.force-quantum 256`; undo with `… clock.force-quantum 0`.
- **Test:** overlay audio buffer and a/v before and after, 10 min of play. Pass: a/v −5 ms or more,
  no crackle. Drop if QUANT is already ≤ 256.

## 9. Quality versus delay

- `PUNKTFUNK_PYROWAVE_BPP=3` at 4:4:4 → about 450 Mbit/s, 25% fewer packets, host pace −1 ms at
  today's per-packet cost [measured cost, guess on result]. Test: owner blind A/B in a text-heavy UI
  and a busy scene. Pass: owner cannot tell. Not needed if item 2 works.

## 10. Decode and other checked parts (leave)

- Decode 1.5 ms: submitted without a wait, CPU-waited once per frame before present; nothing to tune
  (`pf:crates/client/pf-client-video/src/video_pyrowave.rs:1413-1421`). Test 4 measured 0.5 ms GPU.
- Capture: newest frame wins; the queue depth of 4 is a buffer pool, not latency
  (`pf:crates/host/pf-capture/src/macos/mod.rs:57,176`). Overlay queue 0.0 ms.
- 10 s connection: the console's host sweep, a QUIC handshake to each saved host every 10 s
  (`pf:clients/session/src/console.rs:638-643`). It runs during a stream; no setting stops it.
  [measured] 4:4:4 windows with a sweep vs without: encode p99 median 8.2 vs 7.8 ms, send p99 8.8 vs
  10.3 ms (80 vs 293 windows). No visible cost.

## Not worth doing

- **FEC to 0:** on the cable it already sits at 5% (`link health fec_pct=5..5`) [measured], and PyroWave
  protects only the first 15% of a frame (`native/bitrate.rs:374-398`): about 1% of the bytes and
  0.011 µs a packet. It repaired one 0.59% loss window on 1 December.
- **Cipher change:** sealing is 0.25 µs a packet [measured].
- **`present_priority` / `smooth_buffer`:** ignored for PyroWave [source].
- **Client fps cap or `refresh_hz` 89:** the JSON takes it, but then one frame per second repeats;
  drift is already tracked by the cadence clock (`phase.rs:178-186`) [source + guess].
- **Host-side adaptive 4:2:0 or bpp fallback:** see item 3.
- **bpp above 4.0:** needs a patch (registry max 4.0, `pf-host-config/src/registry.rs:500`); +25% bytes
  = +1 ms send; test 4 PSNR is already 38 to 42 dB at 300 to 400 Mbit/s 4:2:0 [measured].
- **HDR chroma siting fix:** the client shifts chroma +0.25 texel for left siting
  (`pf-client-video/shaders/planar_csc.frag:28-35`); our lift pass averages to the centre: half a
  luma pixel. Invisible; owner saw no fringes. Small patch if HDR becomes the main mode.
- **4:4:4 + HDR:** large (see `chroma444_hdr.md`).
- **`render_scale` above 1:** more Mac GPU work, worse contention. At 1:1 the client copies with no
  resampling (`pf:crates/core/punktfunk-core/src/video_fit.rs:158-168`).
- **Input code changes:** no batching found (item 6).
- **Capture queue, encode-to-send handoff (xfer 0.1 ms):** nothing left.
