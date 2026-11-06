# Virtuoso Android 0.920 — Fiabilisation de la version affichée dans Diag & Dev

Base : 0.919. Changement ciblé, sans modification des moteurs ni des commandes.

- Le titre de version de **Réglages → Diag & Dev** n’est plus figé à `APK_0.880`.
- La tuile **Diag & Dev** dans Réglages affiche la même version courante.
- Ces deux libellés sont maintenant calculés à partir de `VERSION` et `ANDROID_BUILD`, alimentés par `version.properties` via `tools/sync_version.py` lors de chaque build.
- Le contrôle `tools/sync_version.py --check` garantit la présence de cette liaison.
- `androidVersion=0.920` et `versionCode=51154`.

Cette version affichée est la **version embarquée dans l’application** ; elle correspond à la version Gradle si l’APK est compilé à partir de ces sources via le processus habituel. Vérifications statiques uniquement ; APK non compilé ici.
