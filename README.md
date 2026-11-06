# Virtuoso Android 0.844 — essai USB haute fréquence

Extraire l’archive puis exécuter `./build-apk.sh` depuis le répertoire du projet.

Reprend la configuration de compilation qui a fonctionné en 0.843 : Gradle 8.13, SDK `/opt/android-sdk`, NDK/CMake sous `~/.mpf3/Android/`.

Le FLAC utilise maintenant un décodage vers un PCM temporaire sur disque puis un transport USB par petits blocs, et un gain numérique de 0 dB. Cette version ne fait **pas** encore de décodage et lecture simultanés ni de bit-perfect 24 bits. Le générateur de tonalité conserve son atténuation de sécurité. Les WAV utilisent encore la voie précédente.

Ne pas considérer le 192 kHz comme validé avant test sur le DAC.

Voir `NOTES-0.844.md`.
