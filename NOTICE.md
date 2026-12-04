# Credits and licences

deckwire builds on the work of these projects. Their copyright notices and licence texts must stay with any
copied or modified code.

| Project | Authors | Licence | Used for |
|---|---|---|---|
| [Punktfunk](https://git.unom.io/unom/punktfunk) | unom and contributors | MIT OR Apache-2.0 | The Mac host, changed by the patches in `mac-host/`; the Deck runs its stock client |
| [PyroWave](https://github.com/Themaister/pyrowave) | Hans-Kristian Arntzen (Themaister) | MIT | Video codec; its Metal encoder is vendored by patch 1 in `mac-host/` |
| [Deck as Controller](https://github.com/jmedina21/deck-as-controller) | jmedina21 | MIT | Base of `deck-plugin/`; its `LICENSE` is kept there |

[deckjoy](https://github.com/Lucaber/deckjoy) by Lucaber inspired the combined gamepad, keyboard and mouse
gadget of the plugin's early versions (removed in 0.6.0). It has no licence, so none of its code was ever
used here.

Exact commits are in `upstream.lock`.

deckwire's own code (the patches, the plugin changes, scripts and docs) is under the MIT licence in
[`LICENSE`](LICENSE). The upstream licences above still apply to the upstream code.
