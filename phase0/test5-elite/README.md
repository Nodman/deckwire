# Test 5: virtual Xbox Elite paddles in GameController

Question: can a virtual Xbox Elite Series 2 (IOHIDUserDevice, as the host builds it) show its
four back paddles to Apple's GameController as `GCXboxGamepad.paddleButton1…4`?

`elite_probe.swift` creates eight pads one after another and checks each from GameController in
the same process. Nothing else needs to run. About 4 minutes; `--only 7` and `--only 8` (the
host's own pads) take 30 seconds each.

| # | Identity | Report |
|---|---|---|
| 1 | 0B22, version 0407 | what the host builds today: 16 bytes, no paddles |
| 2 | 0B22, version 0523 | firmware 5: 20 bytes, paddles in byte 19, Consumer usages |
| 3 | 0B22, version 0523 | as 2, the three last bytes as vendor bytes |
| 4 | 0B05, version 0503 | as 3 (Deck as Controller's Elite) |
| 5 | 0B05, version 0503 | as 2 |
| 6 | 0B05, version 0408 | firmware 4.8: 39 bytes, paddles in byte 17, View as AC Back in byte 16 |
| 7 | 0B13, version 0407 | the host's default Xbox pad (Series), its own descriptor, 17 bytes |
| 8 | 0B05, version 0408 | patch 17's Elite: the host's own descriptor, 39 bytes |

For each variant it also presses ten buttons in two bit layouts: "gapped" (the real pad's, which the
host sends today) and "packed". libvirtualhid saw shifted buttons in GameController with the gapped
layout.

## Run

Needs a signing identity and a provisioning profile with `com.apple.developer.hid.virtual.device`
(the host's development profile works).

```sh
cd phase0/test5-elite
./make_app.sh "<signing identity>" <path/to/profile.provisionprofile>
build/EliteProbe.app/Contents/MacOS/elite-probe | tee ~/deckwire-phase0/elite-probe.txt
```

Do not touch any controller while it runs. Other connected pads are ignored.

## Reading the result

- The summary has one line per variant: GameController profile class, paddle slots present
  (`yyyy`), buttons that arrived under the right name (`gapped`, `packed`, out of 10), paddles that
  arrived as `Paddle 1…4` (out of 4).
- `VERDICT` names the first variant with all four paddles.
- `view16`: View sent as AC Back (byte 16 bit 0) arrived as `Button Options`.
- `rumble`: output reports the pad received while GameController played half a second of
  haptics (the host's rumble path is output report 0x03).
- `--only N` runs one variant; `--hold 0.6` sets the press time in seconds.

## Result (2 December 2026, macOS 27.2, variants 1 to 6)

| # | Profile | Paddle slots | Gapped buttons | Packed buttons | Paddles |
|---|---|---|---|---|---|
| 1 | GCXboxGamepad | none | 9/10 | 2/10 | — |
| 2, 3 | GCXboxGamepad | none | 9/10 | 2/10 | 0/4 |
| 4, 5 | GCXboxGamepad | Paddle 1…4 | 9/10 | 2/10 | 0/4 |
| 6 | GCXboxGamepad | Paddle 1…4 | 9/10 | 2/10 | **4/4** |

- Only 0B05 gets paddle slots; only the 39-byte firmware 4.8 report presses them. 0B22 and the
  20-byte forms never do, whatever the descriptor says. GameController reads the Elite by
  identity and report size, as SDL does.
- Bit 0x01 → `Paddle 1`, 0x02 → `Paddle 2`, 0x04 → `Paddle 3`, 0x08 → `Paddle 4`.
- The gapped button layout (the host's) is right; packed is shifted.
- View as button 11 (bit 10) reached GameController in no variant. Not run yet: variant 7
  checks bit 10 on the host's default 0B13 pad; variants 6 and 8 check View as AC Back in byte 16.

Sources for the layouts: SDL `SDL_hidapi_xboxone.c` (report sizes 20 and 39, paddle and profile
bytes), the Elite firmware 5 Bluetooth descriptor as published by xpadneo (facts only), Deck as
Controller's Elite profile (MIT), libvirtualhid PR 208 (button layout). No code copied.
