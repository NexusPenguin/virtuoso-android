# Virtuoso Android 0.865 — Étape 2

Renderer : GET /virtuoso/discovery/v1/resolve-tracks?udn=uuid:...&id=...&id=...
Résolution en lecture seule de deux identifiants DLNA par une découverte SSDP propre à Android, puis ContentDirectory BrowseMetadata. Aucune modification de playlist ni du moteur audio.

Compilation avec ./build-apk.sh : NDK et CMake téléchargés dans toolchain/ local, APK copié vers FredPlayer. local.properties est réécrit automatiquement par le script.
