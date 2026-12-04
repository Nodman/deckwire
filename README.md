# deckwire

Plug a Steam Deck into a Mac with one USB-C cable and play the Mac's games on it.

The Mac renders the game. The Deck is the screen and the controller. Nothing goes over Wi-Fi, so the
picture can use a bitrate no wireless link would carry: about 600 Mbit/s at the Deck's native
1280×800 and 90 Hz, with full colour resolution (4:4:4).

The idea came up while travelling. I had a MacBook and a Steam Deck in the same bag. The MacBook
could run games at higher settings and frame rates than the Deck. But I wanted a handheld in my
hands, not a laptop on my knees and a controller held separately. So the Mac does the work and the
Deck is what you hold.

> **State of things.** Tested on a MacBook Pro (M4 Pro) and a Steam Deck OLED. It is not packaged:
> you build the Mac side yourself. Expect rough edges and read
> [What does not work yet](#what-does-not-work-yet).

## How it works

```
 Mac                                  USB-C cable                       Steam Deck
┌────────────────────────────┐  (a private two-address network)  ┌─────────────────────────┐
│ game → virtual 1280×800    │                                   │ Punktfunk client        │
│ display → PyroWave encoder │ ──── video + sound, ~600 Mbit/s ─▶│ decodes, shows 90 Hz    │
│ (Metal)                    │                                   │                         │
│ virtual Xbox Elite pad     │ ◀─── sticks, buttons, paddles ────│ the Deck's own controls │
└────────────────────────────┘                                   └─────────────────────────┘
```

Three existing projects do the heavy lifting. deckwire is the glue and the missing pieces:

- **[Punktfunk](https://git.unom.io/unom/punktfunk)** is the streaming software, host and client.
  The Deck runs its stock Flatpak client, untouched. The Mac runs its host plus the patches in
  [`mac-host/`](mac-host/).
- **[PyroWave](https://github.com/Themaister/pyrowave)** is the video codec. It compresses every
  frame on its own, very fast and very lightly, and pays for that with bitrate. That trade only
  makes sense on a wire. Punktfunk had no PyroWave encoder for the Mac; the patches add one in Metal.
- **[Deck as Controller](https://github.com/jmedina21/deck-as-controller)** is where the Deck plugin
  started. It turns the Deck's USB-C port into a USB device. Our fork in [`deck-plugin/`](deck-plugin/)
  keeps that idea and changes the device: instead of a gamepad, the Deck becomes a network adapter,
  and the Mac sees an Ethernet cable.

## What you get

**On the Deck**

- A Decky plugin, "Deckwire", with one switch: *Cable to the Mac*. Turn it on once; after that,
  plugging in is enough.
- A status card for the Mac, one button press away while you play: battery and time left, CPU, GPU,
  temperature, and what the cable is carrying.
- Warnings as toasts: Mac battery at 30% and 10%, Mac running hot.

**On the Mac**

- The Deck's screen as a real 1280×800 90 Hz display, created when the stream starts and removed
  when it ends.
- The Deck's controls as an Xbox Elite controller: sticks, triggers, rumble, and the four back
  buttons as paddles. Games see an ordinary pad.
- *Stay awake with the lid closed while streaming*, a switch in the menu bar. Close the MacBook and
  keep playing. When the stream ends the Mac goes to sleep within about 10 seconds. A small helper
  does this; the host installs it itself and asks for your password once.
- The right stream settings on the cable without a config file. On Wi-Fi the host behaves like
  stock Punktfunk.

## Numbers

All measured on the two machines above. One setup, so read them as "what happened here".

| | |
|---|---|
| Picture | 1280×800, 90 Hz, 8-bit, 4:4:4, PyroWave |
| Bitrate | 599 Mbit/s at 90 Hz, 399 Mbit/s at 60 Hz |
| Stream start | about half a second from connecting to the first frame on the wire (377 ms and 532 ms in two runs) |
| Encoder cost on the Mac | about 1 ms of GPU time per frame |
| What the cable can carry | 3 Gbit/s of UDP with no loss; 5.6 Gbit/s TCP (USB 3 cable, 10 Gbit/s link) |
| On a USB 2 cable | works; the bitrate moves between 280 and 400 Mbit/s by itself |

The stream uses about an eighth of what the cable can carry. The cable is not the limit.

## What you need

- An Apple Silicon Mac. Built and tested on macOS 27; the encoder needs Metal.
- A Steam Deck with [Decky Loader](https://decky.xyz). Tested on the OLED model. The LCD model is
  untested.
- The Punktfunk client on the Deck (Flatpak), version 0.48.0. The patches are made for that version.
- A USB-C cable that carries data at 5 Gbit/s or more. Many charging cables are USB 2 inside. Those
  still work, at about half the bitrate.
- For the Mac build: Xcode's command line tools and Rust.

## Setting it up

The short version. Each step links to the full instructions.

1. **Deck: install the plugin.** Take `Deckwire.zip` from the newest green *deckwire gadget* run
   under Actions and install it in Decky ("Install plugin from ZIP").
   → [`deck-plugin/README.md`](deck-plugin/README.md#installing-on-a-deck)
2. **Deck: allow USB device mode.** One firmware setting, changed once with the plugin's command
   line tool. It keeps a backup of the original.
   → [`deck-plugin/README.md`](deck-plugin/README.md#cli-bindeckwire-gadget)
3. **Mac: build the host.** `mac-host/apply.sh` puts the patches on the pinned Punktfunk source.
   Build, sign and permissions are described there.
   → [`mac-host/README.md`](mac-host/README.md)
4. **Plug in, pair, play.** Turn on *Cable to the Mac*, plug in the cable, add the Mac in the
   Punktfunk client at `10.77.90.2`, pair with the PIN, pick the PyroWave codec, start.

To change the picture quality, open the host's web console → Host settings → Video → *PyroWave
quality*. Empty means automatic. `2` halves the bitrate, which is the setting to try on a weak cable.

## What does not work yet

- **Frame dips in heavy scenes.** With the Mac's GPU above about 90%, the stream drops from 90 to
  70–85 frames per second. The frames are lost before they reach the encoder. The workaround is
  GPU headroom: a frame limit in the game, or a lower render scale. Do not use the game's VSync;
  on the virtual display it halved the frame rate.
- **No gyro and no trackpads through the pad.** The Xbox Elite identity keeps the back buttons but
  has no place for those. A DualSense Edge identity with gyro and touchpad can be chosen with an
  environment variable (`PUNKTFUNK_GAMEPAD=dualsenseedge`).
- **No installer for the Mac.** You build and sign the host yourself.
- **The client's bitrate caption is wrong.** The Deck's Punktfunk client says "about 300 Mbit/s"
  next to PyroWave quality. The host sends what the table above says.
- **One Mac, one Deck.** Other Macs, the LCD Deck and other macOS versions are untested.

## In this repository

| Path | What |
|---|---|
| [`deck-plugin/`](deck-plugin/) | The Decky plugin and the cable service behind it |
| [`mac-host/`](mac-host/) | The patch series for the Punktfunk host, and how to build it |
| [`phase0/`](phase0/) | The first hardware tests that decided whether the idea would hold |
| [`docs/`](docs/) | The dated test ledger, developer notes, and the research from before the build |
| [`STATUS.md`](STATUS.md) | What was verified, and how: on the devices, in CI, or only in unit tests |
| [`upstream.lock`](upstream.lock) | The exact upstream commits everything is built against |

`STATUS.md` is the honest summary; the dated history behind it is
[`docs/test-ledger.md`](docs/test-ledger.md). Nothing counts as working until it ran on the real devices.

## Credits

deckwire stands on other people's work, and none of them are involved in it:

- [Punktfunk](https://git.unom.io/unom/punktfunk) by unom and contributors, MIT or Apache-2.0
- [PyroWave](https://github.com/Themaister/pyrowave) by Hans-Kristian Arntzen, MIT
- [Deck as Controller](https://github.com/jmedina21/deck-as-controller) by jmedina21, MIT

Their licences and copyright notices stay with their code. Details are in [`NOTICE.md`](NOTICE.md).
deckwire's own code is under the MIT licence ([`LICENSE`](LICENSE)).
If something here is broken, it is ours to fix, not theirs.

## Contributing

- Say at which level a change was checked: on the devices, in CI, or in unit tests only. A fix
  counts as done when it was seen on a real Mac and Deck (log, status output, screenshot).
- Keep every upstream copyright notice and licence file. Punktfunk stays a patch series against
  the commit in `upstream.lock`, not a copy of its source.
- Only code whose licence allows it. [deckjoy](https://github.com/Lucaber/deckjoy) has no
  licence: ideas only, never its code.
- Nothing that bypasses DRM, anti-tamper, licence or store checks.
- The repository is public. No game files, certificates, provisioning profiles, signing keys or
  build outputs, and no personal details: names, email addresses, home network addresses, Apple
  team ids, personal bundle ids. Not in commits, logs or test data either.
