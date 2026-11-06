## 0.844
- FLAC : PCM temporaire sur disque et lecture USB par blocs, y compris à 192 kHz (à valider).
- Gain 0 dB sur FLAC USB expérimental ; PCM16 conservé, pas bit-perfect.
- Chemins de compilation 0.843 conservés.
- Retour du DAC à Android non modifié.

## 0.844
- Fréquences USB FLAC 88,2, 96, 192 kHz, SET_CUR 32 bits correct.
- Sélection de fréquence dans Diag & Dev. Pas de changement du lecteur normal.

## 0.841
- Correctif de la transition 48 000 → 44 100 Hz et symétrie de la transition 44 100 → 48 000 Hz au lancement d’un album.
- Toujours faire `SET_CUR`/`GET_CUR` pour la fréquence cible avant de lancer l’album, pas uniquement pour 48 kHz.
- Erreur détaillée `album_clock_change_failed` contenant le diagnostic UAC2.
- Aucun changement du décodeur FLAC, du transport ISO ni du regroupement des artistes.

## 0.840
- Essai album FLAC source 24 bits / 48 kHz ; horloge UAC2 48 kHz vérifiée et transport isochrone cadencé à 48 kHz.
- Maintien du mode album 16/44,1.
- PCM audio/raw décodé en 16 bits par Android : aucune prétention bit-perfect.
