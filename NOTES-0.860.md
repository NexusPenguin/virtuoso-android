# Virtuoso Android 0.860 — Renderer layout and durations

- Fixed-height renderer album view: centred left album art, independently scrolling right track panel; mini-player remains fixed.
- Parse duration in DIDL-Lite and, if present, directly supplied queue fields; current track may use live player duration.
- Unknown track duration stays — rather than being guessed.
- Audio engine unchanged.
- The controller must send each track duration if DIDL-Lite omits it.
