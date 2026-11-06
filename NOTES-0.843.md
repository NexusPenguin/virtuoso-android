# Virtuoso Android 0.844 — correctif transport USB haute fréquence

- Corrige le rejet systématique des paquets USB audio à 88,2/96/192 kHz par la limite codée en dur 5–6 échantillons/microtrame de la version 0.842.
- Dimensionne les buffers isochrones selon le taux réel, en PCM32 stéréo (8 octets/trame), à 8 000 microtrames/s.
- Vérifie la capacité de l’endpoint avant soumission et renvoie EMSGSIZE si insuffisante.
- Préserve le format de décodage PCM16, l’atténuation de 12 dB et les chemins 44,1/48 kHz. Aucun bit-perfect 24 bits annoncé.
- Correctif testé statiquement et par tests Python : la compatibilité réelle du DAC doit encore être confirmée par les journaux d’essai Android.
