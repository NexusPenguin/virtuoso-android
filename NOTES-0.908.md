# Virtuoso Android 0.908 — Migration Albums et pilule de navigation

Base : sources 0.907 validées sur tablette.

- La commande **Albums** rejoint Artistes dans le nouveau bandeau ; elle appelle la fonction préexistante `contextualAlbums()` sans changer sa logique.
- Ordre fixé : Virtuoso | Artistes → Albums, avec séparateur vertical entre le sélecteur de bibliothèque et la pilule de navigation.
- Les deux commandes prennent l'apparence d'une pilule commune. Le groupe dispose d'un défilement horizontal tactile lorsque sa largeur disponible devient insuffisante.
- Le menu déroulant Artistes / Artistes de l'album reste inchangé dans son comportement et n'est pas coupé par la zone de défilement lorsqu'il est ouvert.
- L'ancien bandeau demeure jusqu'à la 0.911 ; son bouton Albums est masqué dans les vues de bibliothèque concernées.
- Aucune modification des fonctions de lecture, du Renderer, du Server ou des traitements USB DAC.

Recette à effectuer sur tablette : menu Virtuoso, menu Artistes, bouton Albums, retour Artistes, défilement sur largeur étroite, deux curseurs, découverte du Renderer depuis Linux.

Contrôles de livraison : syntaxe Python/JavaScript, cohérence de version, archive ZIP. APK non compilé dans cette livraison.
