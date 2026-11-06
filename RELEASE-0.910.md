# Virtuoso Android 0.910 — Bandeau unique

Base: sources 0.909, modifications concentrées dans le rendu Web de `app/src/main/python/fredplayer_beta510.py`, plus `version.properties`.

- Suppression visuelle du bandeau historique des vues de bibliothèque (Artistes, Albums globaux, albums d'artiste), sans supprimer les fonctions utilisées par les autres pages.
- Première ligne : Virtuoso / séparateur / sélecteur Artistes–Albums / Recherche / Visuel / Trier (critère courant et inversion) / déplier / Réglages.
- Sélecteur Artistes–Albums : surbrillance mobile pendant le glissement, activation unique au relâchement. Un appui sur Artistes inactif navigue ; un deuxième appui ouvre son classement.
- Visuel : taille horizontale et proportion verticale, réutilisant les fonctions et clés de mémorisation présentes depuis 0.903.
- Ligne complémentaire repliée par défaut : Tous, Hi-Res, Favoris, Récents, Genres, Playlist, Mur/Liste, Filtres avancés, informations bibliothèque. Les contrôles historiquement inactifs restent inactifs ; la fonction « Tous » garde son comportement existant.
- Trier : alpha/chrono/genres selon les capacités des vues existantes, Playlist en raccourci séparé ; sens croissant/décroissant mémorisé par vue et critère. L'album en cours conserve la priorité visuelle.
- Aucune modification prévue des moteurs audio, du Renderer, du Server ou de l'accès USB.

## Vérifications requises sur tablette

1. Compilation et installation. Contrôler l'absence de débordement du bandeau en paysage, puis en portrait si possible.
2. Changement de source depuis Virtuoso ; navigation Artistes/Albums et menu Artistes ; surbrillance continue pendant glissement, navigation au relâchement.
3. Recherche, taille et proportions des pochettes ; mémorisation distincte par vue ; sens du tri et album en cours prioritaire.
4. Ligne escamotable et ses accès : Genres, Playlist, Mur/Liste, Réglages ; l'interface ne doit pas couvrir les menus.
5. Lecture et reprise depuis le Controller Linux, sortie DAC et absence de régression du Renderer.

Contrôles statiques effectués : compilation Python, analyse de syntaxe JS (Node), intégrité ZIP. Aucun APK compilé et aucun test tactile réel effectué ici.
