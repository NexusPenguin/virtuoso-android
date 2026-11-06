# Virtuoso Android 0.868 — Étape 4C (affichage de la file USB UPnP)

- Basé sur Android 0.867, sans modification du moteur USB natif ni des fonctions de transport audio.
- Enregistre sur le Renderer les métadonnées résolues localement par BrowseMetadata : titres, artistes, albums, pochettes, durées.
- Utilise `UsbExclusiveSession.libraryQueueStatus()` pour la piste courante, la progression approximative et l'état de lecture dans `/api/state`.
- Expose la file USB via l'endpoint de file distante existant, accessible depuis le bandeau du lecteur, avec navigation piste par piste.
- Route lecture/pause/arrêt et piste précédente/suivante vers la session USB native active, sans basculer sur Android MediaPlayer.
- Le temps affiché est estimé à partir de l'horloge du worker USB ; ce n'est pas une mesure exacte de la position des échantillons effectivement joués par le DAC.
- Aucun changement Linux requis : Linux 5.10.075.

## Test réel à effectuer

Relancer le test USB 4B avec deux pistes DLNA, confirmer pochette, titre, durée, progression, affichage de la file et passage automatique à la deuxième piste (Controller fermé). Vérifier à nouveau 44,1 kHz sur le Khadas. Non testé matériellement ici.
