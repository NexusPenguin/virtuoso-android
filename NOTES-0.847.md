# Virtuoso Android 0.847 — assistant USB guidé (bêta de développement)

- Diag & Dev présente désormais un seul parcours guidé : démarrage, autorisation, contrôle d'horloge, test sonore avec confirmation Oui/Non, répertoire FLAC, analyse des fréquences/résolutions et lecture.
- Dernier dossier mémorisé et permission SAF persistante contrôlée avant réutilisation. Pour choisir un autre dossier : sélecteur Android puis « Utiliser le dossier mémorisé ».
- Résolution et fréquence des fichiers FLAC identifiées dans l'en-tête STREAMINFO. Les valeurs inconnues ne sont pas inventées. Les albums de formats mélangés sont refusés par le moteur de test actuel.
- Deux actions demandées pendant la lecture : arrêter la piste / arrêter l'album. **Limite actuelle : le moteur natif interrompt l'album dans les deux cas**. L'interface le signale au lieu de masquer cette limite.
- Après arrêt, question « Écoute d'un autre échantillon ? » : Oui conserve le DAC, Non le restitue à Android.
- Résultat lisible, détails optionnels, export volontaire d'un rapport minimal ne comprenant ni noms de fichiers ni chemins personnels. Envoi automatique désactivé pour ce parcours.
- La validation intégrale des 24 bits entre FLAC et DAC ainsi que l'intégration au lecteur principal et le gapless ne sont **pas** établis par ce jalon.
- Structure Gradle 8.13, NDK 27, CMake 3.22.1 et script conservés ; version APK 0.847, copie de l'APK à la racine du dossier virt847.

Vérifications : syntaxe Python, JavaScript et shell ; **compilation APK Android réelle à confirmer**. Cette livraison n'est pas certifiée fonctionnelle tant que les tests sur téléphone n'ont pas été effectués.
