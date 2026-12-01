# AGENTS.md: deckwire

A Steam Deck as a wired display and controller for an Apple Silicon Mac over one USB-C cable.
Read `README.md`, then `HANDOFF.md` and `STATUS.md`.

## Rules
- Nothing in git that is not ours to publish: no game files, saves, certificates, provisioning
  profiles, signing keys or build outputs (`.gitignore` covers the usual ones).
- Nothing that bypasses DRM, anti-tamper, licence or store checks.
- The repository is public. No personal details: no names, email addresses, home or network
  addresses, Apple team ids or personal bundle ids. Not in commits, logs or test data either.
- deckjoy has no licence: ideas only, never its code. Keep every upstream copyright notice and
  licence file (Deck as Controller in `deck-plugin/`, Punktfunk and PyroWave in `NOTICE.md`).
- Upstreams are pinned in `upstream.lock`; `scripts/fetch-upstream.sh` checks them out into
  `.upstream/` (not in git). Punktfunk changes are a patch series in `mac-host/patches/`, not a copy.

## Verification levels
A result counts only at the level it was checked; `STATUS.md` records each one.
- **written**: code exists.
- **unit-tested**: logic tested off the device.
- **CI-run**: built and run on a hosted machine (GitHub macOS runner, or the Linux VM with
  `dummy_hcd`). Not the owner's hardware.
- **device-verified**: run on the real Mac and the real Steam Deck.

Verify on the device (log, status output, screenshot, overlay) before calling anything fixed.
