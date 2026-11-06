# Étape 4B — 0.867 (expérimentale)

- Controller Linux 5.10.075 : bibliothèque DLNA uniquement.
- Commande authentifiée `queue.replace.upnp.usb` : uniquement UUID serveur + 2 ObjectID.
- Android résout les deux FLAC sur le MediaServer, utilise `UsbExclusiveSession.startLibraryQueue`.
- Ce moteur télécharge les FLAC en cache temporaire privé, décode nativement et envoie le PCM directement au DAC USB.
- Aucun fallback MediaPlayer : erreur explicite si moteur USB indisponible.
- Interroger `usb.library.status` pour lire état, index, fréquence et erreurs ; `usb.library.stop` pour arrêter.
- La file USB poursuit sa lecture indépendamment du Controller. La file UPnP de l'étape 3 n'est pas modifiée.
- Expérience non validée sur appareils. Mesurer la fréquence affichée par le Khadas Tea Pro ; ne pas supposer le bit-perfect vérifié.
