# Virtuoso Android 0.866 — Étape 4A

- Diagnostic distant authentifié via association Controller/Renderer existante.
- Actions explicites : état / demande de permission sur Android / prise de contrôle de l’interface AudioControl / libération.
- Les autorisations USB ne sont jamais accordées automatiquement par Linux ; Android affiche sa demande système sur la tablette.
- Réservation = `UsbExclusiveSession.claim`, n’implique PAS sortie audio bit-perfect. Aucun changement du moteur de lecture ni de la playlist.
- Si le DAC était déjà réservé sur la tablette, l’état est affiché sans réclamer de seconde réservation.
- La libération peut nécessiter de rebrancher le DAC pour rétablir la sortie Android.
