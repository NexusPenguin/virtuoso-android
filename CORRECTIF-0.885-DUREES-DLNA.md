# Virtuoso Android 0.885 — Durées DLNA

Base : 0.884 (paroles Renderer conservées).

- `virtuoso_media_server.py` : la fonction `_item()` ajoute l’attribut UPnP `duration="HH:MM:SS"` à `<res>` lorsque le catalogue SAF contient un `duration_ms` valide.
- Durée absente ou invalide : attribut omis (pas de valeur inventée).
- Aucun changement au moteur USB, à la lecture Gapless, aux paroles ou au Controller Linux.
- Version Android portée à 0.885.

## Essai conseillé

Installer l'APK compilé, rafraîchir la source DLNA sur le Controller Linux, relancer la lecture distante d'une piste dont la durée est connue. Si le Controller réutilise d'anciennes métadonnées, forcer sa mise à jour de source.

Validation : syntaxe Python, tests unitaires de conversion et génération DIDL-Lite OK. APK et matériel réel : non testés ici.
