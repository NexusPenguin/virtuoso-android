# Android 0.858 — Renderer, vue album distante

- La pochette du bandeau ouvre une vue album à deux colonnes (pochette / pistes), proche de la lecture locale.
- Les métadonnées manquantes sont extraites du DIDL-Lite de chaque piste : titre, artiste, album, pochette, numéro de disque/piste, durée si connue.
- Un appui sur une piste reçue lance celle-ci directement sur le Renderer.
- Préservation de la file, de Play/Pause et du moteur Android existant.
- Limitations : durée et numéros absents si le contrôleur ne les transmet pas en DIDL; les options de mode gapless ne sont pas dupliquées pour le Renderer.
- Code source à compiler et tester sur la tablette ; pas de validation Android réelle.
