# Version centralisée — Android 0.875

Source unique : `version.properties` (`androidVersion`, `productSeries`, `versionCode`).

- Gradle récupère `versionName`, `versionCode` et le nom du fichier APK depuis ce fichier.
- Le splash Java lit à l’exécution la version réellement installée dans le PackageManager.
- Gradle exécute `tools/sync_version.py --sync` avant la compilation pour mettre à jour les versions dans les vues Python/Web, y compris la page de réglages, le menu Version et les diagnostics.
- `build-apk.sh` récupère le nom de livraison depuis `version.properties`.
- Contrôle manuel ou CI : `python3 tools/sync_version.py --check` (échec si incohérence).

Le répertoire source est nommé `Virtuoso_0.875` pour lever l’ambiguïté avec la 0.869. Il s'agit d'une correction d'identité de livraison, pas d'une validation des fonctions audio.
