# Virtuoso 0.842 — trois nouvelles fréquences (expérimental)

- Ajout lecture d’album FLAC à 88,2 / 96 / 192 kHz dans Diag & Dev.
- Correction de la requête UAC2 SET_CUR : encodage little-endian sur 4 octets (crucial dès 65 536 Hz).
- Validation de l’horloge par GET_CUR avant lecture et cadencement isochrone adapté.
- PCM16 uniquement, atténuation de 12 dB ; **24 bits bit-perfect non pris en charge**.
- Taille du PCM en mémoire limitée à 96 Mio ; à 192 kHz les pistes longues peuvent échouer.
- Changement manuel d’album : arrêter la lecture avant de relancer.
- Lecture à fréquence native depuis le lecteur principal : **non implémentée dans cette version**.
- Conserver 0.841 comme version de repli.
