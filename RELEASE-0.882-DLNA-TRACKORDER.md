# Virtuoso Android 0.882 — DLNA track order

Base: 0.881 resident USB REV1. Target: Linux Controller 5.11.004.

- Publish UPnP `originalTrackNumber` from SAF catalogue `track` and optional `discNumber` from `disc`.
- Read `03` and `03/12`; preserve legacy DXXX encoding only if disc absent.
- Sort DLNA album track containers by disc and track with stable fallback.
- Keep library grouping, USB audio engine, renderer and background resident service unchanged.

Not tested on real Xiaomi or live UPnP client. Re-index is not expected to be necessary; restarting the DLNA server and refreshing the Linux source may be needed.
