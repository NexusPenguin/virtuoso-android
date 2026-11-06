# Virtuoso Android 0.865 — correction ciblée de l’étape 2

Deux vérifications de présence de ressource audio XML remplacent `bool(res)` par `res is not None`. Aucun changement des moteurs audio, playlists ni des commandes.

Le script de build autonome 0.863 est conservé : NDK/CMake locaux au répertoire `toolchain/` et copie de l’APK dans le dossier FredPlayer configuré.

La correction est validée statiquement ; aucun essai réel sur Android dans cet environnement.
