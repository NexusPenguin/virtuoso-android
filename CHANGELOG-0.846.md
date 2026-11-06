# Virtuoso 0.846 — Premier transport musical PCM24 expérimental

- Conservation de la structure Gradle/SDK/NDK/CMake de la 0.844 buildfix2.
- Décodage FLAC stéréo 24 bits demandé au décodeur Android dans un fichier temporaire PCM24 packed, sans conversion intentionnelle en PCM16.
- Vérification de la résolution source dans STREAMINFO FLAC : refus si le fichier n'est pas 24 bits.
- **Échec explicite** si Android ne fournit pas une sortie 24 bits packed, plutôt que d'afficher faussement du bit-perfect.
- Transport USB isochrone : conversion exacte PCM24 packed little-endian vers PCM32 left-aligned à gain unitaire.
- Boutons de tests PCM24 48 / 96 / 192 kHz dans Diag & Dev (album choisi), avec diagnostics et ancien moteur PCM16 préservé.
- APK final copié à la racine de `virt846/`.

## Non livré à ce stade

- Le raccordement au lecteur musical principal, le décodage entièrement en flux continu, la pause/reprise/seek via l'interface principale et le véritable gapless.
- L'intégrité bit-perfect de bout en bout sur un DAC physique.

Ce jalon est destiné à déterminer si Android livre réellement le PCM24 sur l'appareil utilisé. Il n'est pas encore le chantier définitif demandé.
