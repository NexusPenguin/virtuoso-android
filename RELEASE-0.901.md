# Virtuoso Android 0.901 — interface bibliothèque

Base : 0.900 Rev1, qui redimensionne correctement les pochettes.

- Nouvelle barre compacte visuelle au-dessus du mur : tri déroulant, filtres, large curseur arrondi, statistiques sur une colonne et deux commandes superposées (réglages et recherche).
- Intégration des commandes dans les barres existantes sans toucher aux moteurs audio, USB, SAF, au service résident ou aux services DLNA.
- Logo/menu source « Virtuoso » ; les choix de vue existants restent disponibles.
- Grilles fluides et redimensionnement conservés.
- Statistiques chargées UNIQUEMENT depuis un cache existant : les nombres peuvent apparaître comme « — » si aucun calcul précédent n'existe ; pas d'indexation provoquée par la nouvelle interface. La durée totale est à implémenter.
- Filtres Hi-Res, Favoris et Récents : visibles mais désactivés dans cette livraison car le modèle de favoris et la logique de filtre ne sont pas encore implémentés. Aucun faux filtre.
- La nouvelle présentation à quatre panneaux de l'écran Lecture n'est pas encore implémentée.

Tests : syntaxe Python et JavaScript, version.properties synchronisé, intégrité ZIP. Compilation APK et vérification sur tablette NON réalisées.
