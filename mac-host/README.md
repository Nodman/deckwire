# mac-host: the Punktfunk host for the cable

A patch series against [Punktfunk](https://git.unom.io/unom/punktfunk) v0.48.0 (commit `4fb9261`,
see [`../upstream.lock`](../upstream.lock)). Punktfunk's code is not copied here; `apply.sh` puts
the patches on a checkout of the pinned commit. The patched macOS host:

- encodes **PyroWave** with the Metal port from upstream PyroWave (commit `a32b05e`, MIT), at
  4:2:0, 4:4:4 and HDR;
- gives a session on the Deckwire cable its stream settings by itself;
- gives the Deck a virtual **Xbox Elite** pad with its four back buttons;
- keeps a MacBook awake with the **lid closed** while a stream runs, through a small root helper
  it installs itself ([`lidawake/`](lidawake/));
- serves a read-only status page to the Deck's panel.

Patches 1 to 27 run on a MacBook Pro (M4 Pro, macOS 27.2) with a Steam Deck OLED. CI builds and
tests the series on a hosted macOS 26 VM. What was checked and how: [`../STATUS.md`](../STATUS.md).

| Path | What |
|---|---|
| `patches/0001…0027-*.patch` | The series, in order (`git format-patch`) |
| `apply.sh` | Applies it to a clean checkout of the pin, as commits on a branch. POSIX `sh` |
| `lidawake/` | The lid-awake helper: one Swift file, its tests and its own README |
| `ci/` | CI tools: a decode check against upstream's Metal decoder, a loopback session, and a CI-only relaxation for the VM's GPU |

## The series

"Optional" patches can be left out. "Diagnosis" patches only add log lines. Each patch file
starts with its full commit message: what changed, why, and how it was tested.

| # | What it does |
|---|---|
| 1 | Vendors the encoder half of upstream PyroWave's `metal/` directory, byte for byte, with its licence |
| 2 | Clamps the Metal encoder's rate-control saving to 16 bits. A guard, see [below](#patch-2-is-a-guard-not-a-fix) |
| 3 | Adds `pyrowave-metal-sys`, the crate that compiles and binds the Metal encoder |
| 4 | Builds Punktfunk's PyroWave wire framing on macOS; one shared packetize step |
| 5 | *Optional.* Linux and Windows use that shared packetize step too. No behaviour change |
| 6 | The macOS PyroWave encoder backend |
| 7 | The macOS host offers PyroWave to clients |
| 8 | Fixes the menu bar UI build for Swift 6.3 (not PyroWave) |
| 9 | *Optional.* The mDNS advert also carries the host's cable address |
| 10 | `PUNKTFUNK_PYROWAVE_BPP` outranks the client's quality, up to 4.0 bits per pixel |
| 11 | PyroWave HDR: 10-bit 4:2:0, BT.2020 PQ |
| 12 | PyroWave 4:4:4, 8-bit SDR, with a Metal pass from BGRA to three planes |
| 13 | Asks ScreenCaptureKit for half a frame interval: 89–90 new frames per second instead of 84–85 |
| 14 | Takes the CPU wait out of the 4:4:4 conversion |
| 15 | A Steam Deck pad becomes a DualSense Edge on macOS, so the back buttons survive |
| 16 | Every pad type macOS cannot build becomes a DualSense Edge too |
| 17 | The macOS Xbox Elite gets its four paddles (`045E:0B05`, 39-byte report) |
| 18 | *Diagnosis.* Logs a mouse button press or release the injector drops |
| 19 | The first session after a host start already uses large packets when the path carries them |
| 20 | Read-only Mac status for the Deck's panel, answered on the cable only |
| 21 | Holds the lid-awake helper while a native session runs |
| 22 | Lid-closed switch in the menu bar panel |
| 23 | *Diagnosis.* Counts what ScreenCaptureKit delivers per 2 s window |
| 24 | The menu bar installs, updates and removes the lid-awake helper |
| 25 | A Steam Deck gets the Xbox Elite by default |
| 26 | A cable session gets 4.0 bits per pixel and burst delivery with no configuration |
| 27 | The web console's "PyroWave quality override" outranks the cable default |

## Build

You need an Apple silicon Mac, **full Xcode** (the menu bar UI needs `xcstringstool` and
`actool`), rustup (the pin selects Rust 1.96.0), CMake (`brew install cmake`) and network access
for bun. CI builds with Xcode 26.6 on macOS 26; the test Mac's builds were made on macOS 27.2.

From this repository's root:

```sh
scripts/fetch-upstream.sh
git clone .upstream/punktfunk ~/src/punktfunk-deckwire
sh mac-host/apply.sh ~/src/punktfunk-deckwire        # branch deckwire/pyrowave-metal
swiftc -swift-version 5 -O -parse-as-library -target arm64-apple-macos15 \
  mac-host/lidawake/lidawake.swift -o /tmp/deckwire-lidawake

cd ~/src/punktfunk-deckwire
cargo build --release --locked -p punktfunk-host
BUN="$(sh packaging/macos/fetch-bun.sh)"
sh packaging/macos/build-payloads.sh -u "$BUN" -o /tmp/pf-payloads
sh packaging/macos/bundle.sh -b target/release/punktfunk-host -i - -v 0.48.0 \
  -o ~/Applications/deckwire -u "$BUN" -w /tmp/pf-payloads -k /tmp/deckwire-lidawake
```

- These are the commands CI runs. `bundle.sh` prints the app's path; `-k` bundles the lid-awake
  helper so the menu bar can install it.
- With CMake 4, `export CMAKE_POLICY_VERSION_MINIMUM=3.5` first if the libopus build complains.

### Signing

`-i -` above makes an **ad-hoc** signature. That is enough for picture, sound, mouse and keyboard.
It has two costs:

- **No controller.** macOS lets only a build with Apple's `com.apple.developer.hid.virtual.device`
  entitlement create a virtual gamepad. The host logs "needs the HID virtual device entitlement".
- **Permissions are lost on every rebuild**, because an ad-hoc signature is a hash of that build.

For the controller, sign with an Apple Development certificate and a provisioning profile that
carries the entitlement. What worked on the test Mac:

- An Apple developer account gets "HID Virtual Device (development)" without a request. It must
  be ticked on the App ID's Capabilities tab and the profile regenerated, or the profile lacks
  the key.
- The app has its own bundle id (not the stock `io.unom.punktfunk.host`), the profile embedded,
  and the entitlements of upstream's `packaging/macos/host.entitlements`.
- `bundle.sh` takes the identity, profile and team as `-i <identity> -p <profile> -t <team id>`.
  This project did not use that form: the test Mac's app was assembled and signed by hand with
  `codesign` (developer identity, hardened runtime, the entitlements files).
- The helper inside the app is signed with `--identifier io.github.deckwire.lidawake` and no
  entitlements. The host checks that signature before it installs the helper.
- With such a signature macOS keeps its permission grants across rebuilds.
- Keep team ids, bundle ids, profiles and certificates out of git.

**The CI artifact.** Every run of the `deckwire mac-host` workflow uploads an ad-hoc signed app
(`punktfunk-host-deckwire-<commit>`, kept 90 days). It is good for a first look at the picture:
unzip, move it out of `/Applications`, clear the quarantine flag
(`xattr -dr com.apple.quarantine "Punktfunk Host.app"`). It has no controller, for the reason
above. An early CI build ran on the test Mac on 1 December 2026; later ones were not tried there.

## First run

1. **Get the stock host out of the way.** An ad-hoc build shares the stock app's bundle id,
   ports, login agent and config folder (`~/.config/punktfunk`). If the stock host runs, opening
   the patched app only brings the stock one to the front. In the stock app turn **Start at
   Login** off and quit it; `pgrep -lf punktfunk-host` must print nothing. Pairings and settings
   carry over both ways.
2. **Permissions.** The setup window lists them: Screen & System Audio Recording (picture and
   sound), Local Network (the Deck cannot reach the host without it), Accessibility (mouse and
   keyboard from the Deck).
3. **The Deck's client.** The stock Punktfunk Flatpak (`io.unom.punktfunk`), version 0.48.0. The
   Flatpak updates itself; a client ahead of the host can stop working. Hold it with
   `flatpak mask io.unom.punktfunk` (undo: `flatpak mask --remove io.unom.punktfunk`).
4. **Add the Mac by its cable address.** With the cable up ([`../deck-plugin/`](../deck-plugin/)),
   in the client: Add host → `10.77.90.2`. A host added by address pairs by PIN: menu bar →
   **Pair a Device** shows a 4-digit PIN.
5. **Client settings.** Video codec: PyroWave. For the sharpest picture: HDR off, Full chroma on
   (4:4:4). With HDR on, the session is 10-bit 4:2:0.
6. **Check the path.** The host log (`~/.config/punktfunk/logs/host.log`, menu: Open Logs Folder)
   must say `peer=10.77.90.1` on the `client connected` line. With the Deck's Wi-Fi on, a host
   found by discovery may be reached over Wi-Fi instead.

## Settings

**Quality.** On the cable nothing needs to be set.

| Session | PyroWave quality | Delivery |
|---|---|---|
| On the Deckwire cable | 4.0 bits per pixel: 599 Mbit/s at 1280×800, 90 Hz, 4:4:4 | burst |
| Anywhere else | the client's own (at most 2.0), as stock Punktfunk | the client's, as stock |

- A cable session: both ends on the cable network, the Mac's interface holding its address as a /30.
- **Web console → Host settings → Video → "PyroWave quality override":** empty means automatic.
  A saved value applies to every PyroWave session, Wi-Fi too. `2` gives about 300 Mbit/s, the
  value to try on a USB 2 cable. **Reset** returns to automatic. It applies from the next session.
- The log line `session quality and delivery chosen` names the value and where it came from.

**Controller.** The client's *Controller type* picks the pad the Mac sees.

| Client choice | Pad on the Mac | Deck back buttons |
|---|---|---|
| Automatic or Steam Deck, on a Deck | Xbox Elite Series 2 | Kept, as paddles 1 to 4 (R4, R5, L4, L5), also in Apple's GameController |
| DualSense, DualSense Edge | DualSense Edge | Kept as raw HID; games that use only GameController do not see them |
| Xbox One, Xbox 360, DualShock 4, Switch pads | The matching Xbox, DualShock 4 or Switch Pro pad | Dropped |

The Xbox Elite has rumble but no gyro and no trackpads. For those, choose DualSense in the client.

**`host.env`.** Optional. The app is started by Finder or launchd, so it reads
`~/.config/punktfunk/host.env` at start (`KEY=value` lines; only `PUNKTFUNK_*` and `RUST_LOG`).
Restart the host after a change. Variables outrank the web console.

| Variable | Effect |
|---|---|
| `PUNKTFUNK_PYROWAVE_BPP=<0.25–4.0>` | Quality for every PyroWave session |
| `PUNKTFUNK_DELIVERY=auto` | Stock pacing on the cable instead of burst |
| `PUNKTFUNK_GAMEPAD=dualsenseedge` | A Deck gets the DualSense Edge instead of the Xbox Elite (`dualsense`: a plain DualSense) |
| `PUNKTFUNK_ENCODER=pyrowave` | PyroWave for a client whose codec is on Automatic |
| `PUNKTFUNK_10BIT=0` | Never HDR |
| `PUNKTFUNK_LID_AWAKE=1` | Same as the menu bar switch; greys the switch out |
| `PUNKTFUNK_DECKWIRE_STATUS_PORT=0` | Turns the status page off (default port 47970) |
| `PUNKTFUNK_PERF=1`, `RUST_LOG=info,pf_encode=debug,pf_inject=debug` | Timing lines every 2 s (encoder GPU time, capture counts) and more log detail |

## Mac status page

`GET http://10.77.90.2:47970/deckwire/v1/status` answers one JSON object for the Deck's panel:
battery, CPU and GPU load, thermal state, temperatures, lid, lid-closed state, sessions, versions.
Only a connection with both ends on the cable network is answered; anything else is closed
without a reply. Values are up to 5 s old. The temperatures come from a private macOS interface,
kept in one module that is easy to drop.

## Lid-closed play

The switch **Stay awake with the lid closed while streaming** is in the menu bar panel (also in
the web console). Default off.

- Turning it on the first time shows a warning, then the macOS password dialog, then installs
  the helper. **Update…** and **Remove helper…** sit under the switch, and are hidden while a
  stream holds the Mac awake.
- While a native session runs, the Mac does not sleep when the lid closes. When the last session
  ends the hold is released at once. If the lid is closed then, the helper puts the Mac to sleep
  after about 5 s, unless the stream started in a desk setup (lid already closed, or an
  external display on power).
- Moonlight (GameStream) sessions do not hold.

The security model, in short:

- The helper is a root LaunchDaemon, `/Library/PrivilegedHelperTools/deckwire-lidawake`, label
  `io.github.deckwire.lidawake`. launchd starts it on demand; it exits after 30 s idle. It is
  never on the network.
- It does one thing: `pmset -a disablesleep 1` while a client holds its Unix socket and pings
  every 10 s, and `0` in every other case: stream end, host quit or crash, 30 s without a ping,
  its own start, shutdown.
- The socket is mode 0600, owned by the installing user, and the helper checks the peer's uid.
- It stops by itself at 5% battery or a serious thermal state.
- Install: root runs one fixed script. It copies the bundled helper to a root-owned folder,
  checks the copy's code signature against the running host (same team and the identifier above;
  an ad-hoc host pins the exact binary), and only then runs it.
- Not tested on a device: the battery and thermal stops, Cancel or a wrong password in the dialog.
- The full failure table and the residual risks: [`lidawake/README.md`](lidawake/README.md).

## Troubleshooting

| What you see | Look at |
|---|---|
| The stock host's window appears, or no picture | The stock host is still running, or Screen Recording is not granted to *this* build (First run, steps 1 and 2) |
| The Deck's overlay names HEVC, not PyroWave | The stock host is serving. It lists PyroWave but does not stream it |
| No controller in the game | Ad-hoc build: no entitlement ([Signing](#signing)). Log: "needs the HID virtual device entitlement" |
| Back buttons do nothing | The client's Controller type; see the table above. Log: `client gamepad served as an Xbox Elite` |
| Frame rate dips in heavy scenes | The Mac's GPU is full. Limit the game's frame rate or lower its render scale. Do not use the game's VSync on the virtual display |
| Lower bitrate than expected, packet loss | `peer=` in the log is not `10.77.90.1`: the stream runs over Wi-Fi. Or the cable is USB 2 |
| The saved quality seems ignored, or applies on Wi-Fi too | The override field holds a value. Press **Reset** |
| The lid switch is grey | The helper is missing, or `PUNKTFUNK_LID_AWAKE` is set in `host.env` |
| The client connects but shows nothing after a Flatpak update | Client and host versions differ. The host is 0.48.0 |

## More for developers

- [`../docs/mac-host-design.md`](../docs/mac-host-design.md): why the Deck can decode the Mac's
  stream, and the encoder backend's design decisions.
- [`../docs/mac-host-verification.md`](../docs/mac-host-verification.md): what CI checks, the
  encoder smoke test and decode check, where to look in the code when a stream fails.
- [`../docs/research-notes/`](../docs/research-notes/): notes from before each feature was built.

### Patch 2 is a guard, not a fix

Patch 2 clamps a value in the Metal rate control, as Punktfunk's own patch does for the Vulkan
encoder. At the pinned PyroWave commit the clamp never changes a value; it keeps the two rate
controls identical should upstream change. The proof is in the design notes.

## Licence

The patches change Punktfunk (MIT OR Apache-2.0) and vendor part of PyroWave (MIT). Both
projects' licence texts and copyright notices stay with their code: patch 1 adds PyroWave's
licence and a note of origin next to the vendored files, and Punktfunk's third-party notices
are regenerated. See [`../NOTICE.md`](../NOTICE.md). The lid-awake helper and the CI tools are
this project's own.
