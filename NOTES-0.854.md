# Virtuoso 0.854 — correction de lancement interface

La version 0.853 ajoutait une accolade JavaScript supplémentaire juste après le bloc `catch` de `updateLyricsPanel`, produisant une erreur de syntaxe JavaScript et empêchant l’initialisation de l’interface. La 0.854 retire exclusivement cette accolade, conserve les autres améliorations 0.853, et actualise versionCode/versionName/nom de l’APK.

Tests : contrôle syntaxique du JS embarqué extrait de HTML_NAV, syntaxe Python, suite Python (les éventuels échecs hérités sont documentés séparément). APK Android non compilé ici, test sur appareil requis.
