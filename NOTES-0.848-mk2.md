# Virtuoso 0.848 mk2 — dr_flac unifié

- Tous les FLAC stéréo de 16 et 24 bits passent par le même décodeur natif `dr_flac` (blocs de 4096 trames).
- Les FLAC 16 bits produisent du PCM16 little-endian et continuent d'utiliser le transport USB PCM16 existant.
- Les FLAC 24 bits produisent du PCM24 little-endian et utilisent le transport USB PCM24 existant.
- Refus explicite des autres profondeurs de bits plutôt que d'inventer un résultat bit-perfect.
- Les WAV et autres formats conservent leurs chemins existants.
- La structure Gradle/NDK/CMake et la version numérique **0.848** sont inchangées.
- Le décodage reste préparé sur disque : le gapless et le raccordement au lecteur principal ne sont pas encore achevés.
- Compilation Android complète et tests réels sur DAC à valider avant de déclarer la version fonctionnelle.
