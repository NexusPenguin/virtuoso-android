# Virtuoso Android 0.852 — DLNA vers DAC USB (candidate)

- Sources de référence : 0.851.
- Le choix du moteur Virtuoso est accessible avec une bibliothèque UPnP/DLNA sélectionnée.
- Le moteur accepte les URL HTTP(S) FLAC et garde les URI content:// locaux.
- Téléchargement du FLAC original dans le cache privé Android avant décodage natif `dr_flac` et émission PCM USB, sans transcodage DLNA volontaire.
- Limitations : premier démarrage de chaque piste après téléchargement intégral ; **pas encore de flux progressif, de seek ni de gapless** ; taille maximale 2 Gio ; les URL nécessitant un en-tête d'authentification particulier ne sont pas prises en charge ; la qualité bit-perfect de bout en bout reste à démontrer.
- Les tags/paroles et le moteur USB natif ne sont pas modifiés.
- Contrôles de code et tests Python à consulter dans le retour de livraison. Compilation APK sur SDK Android et essai sur DAC nécessaires.
