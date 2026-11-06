# Virtuoso Android 0.857 — validation Renderer / bandeau

Base : 0.856.

- Réaffirme les métadonnées Renderer dans le mini-bandeau : titre, artiste, album et mention Renderer Virtuoso.
- Play/Pause : gestion explicite des erreurs réseau / HTTP au lieu d’une action silencieuse.
- Tests de non-régression pour affichage du titre lors d’une lecture UPnP et pause/reprise depuis la tablette.
- Aucun changement de moteur audio : Renderer utilise encore Android MediaPlayer, donc bit-perfect NON garanti.
- Next/Previous reste limité à une file reçue ou à la piste suivante communiquée par le contrôleur.
- Version de sources uniquement ; APK non compilé ni testé sur tablette.

Test prioritaire : EPYC (contrôleur) → Virtuoso Android (Renderer) → titre et pause/reprise sur tablette.
Si validé, conserver 0.857 comme référence avant le chantier Virtuoso USB.
