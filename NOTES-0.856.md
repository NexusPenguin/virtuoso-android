# Virtuoso 0.856 — Free Fritz Reiner

Base : sources de la version 0.855 expérimentale à démarrage progressif, testée par l’utilisateur en USB 16/44,1, 24/48 et 24/96.

- Suppression du refus des files de plus de 200 pistes dans Python et Java.
- Une seule file en mémoire (URI et titres) ; les fichiers audio restent traités piste par piste, comme en 0.855.
- Aucune modification du décodeur natif FLAC ni du transport USB.
- Numérotation 0.856 (versionCode 51107), nom de l’APK, interface et build-apk.sh.

Tests recommandés : file de 756 pistes, démarrage depuis différentes positions, transition 199 -> 200 -> 201, arrêt/reprise, passage à un autre album, et lecture 4 h.

Attention : archive de sources, pas APK compilé ici. La construction Android est à effectuer sur l'environnement Arch configuré avec ./build-apk.sh.
