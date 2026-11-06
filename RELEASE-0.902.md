# Virtuoso Android 0.902 — proportions des pochettes

Base : 0.901. Périmètre strictement visuel.

- Nouveau curseur vertical arrondi à droite du curseur horizontal, entre les commandes et les statistiques, occupant les deux lignes du bandeau.
- Réglage de ratio entre 1:1 (carré) et 1.28:1 (rectangle horizontal modéré), défaut 1.07:1.
- Aucun étirement : recadrage centré via `object-fit: cover`, ratios originaux préservés.
- Persistance par vue via localStorage, indépendante de la taille des pochettes.
- Loupe sous la roue dentée conservée de la 0.901.
- Aucune modification du moteur audio, de DLNA, du SAF ou du service résident.

Contrôles statiques de syntaxe et ZIP réalisés ; pas de compilation APK ni de test sur tablette.
