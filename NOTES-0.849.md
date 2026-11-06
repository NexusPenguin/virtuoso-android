# Virtuoso 0.849 — correctif 24/88,2 kHz

Base : 0.848 mk2 (dr_flac commun aux FLAC 16 et 24 bits).

- Assistant : le format 24 bits / 88 200 Hz emprunte maintenant la route PCM24 native.
- Serveur Python : nouvel endpoint POST /api/usb/album-play-pcm24-88200.
- Session Java : startAlbum24_88() appelle startAlbumAtRate(..., 88200, true).
- Affichage : si le démarrage est refusé, le message d'erreur apparaît. Les échecs signalés par le suivi d'album sont remontés dans le résultat du diagnostic.
- Version 0.849 dans Gradle et APK à la racine de virt849/.

Ce correctif ne change ni dr_flac, ni le transport isochrone, ni la structure de compilation. L'audibilité et les transitions sont à tester sur le téléphone ; la lecture gapless et le raccordement au lecteur principal restent hors du périmètre de ce correctif.
