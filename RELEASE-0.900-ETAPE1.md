# Virtuoso Android 0.900 — Étape 1 : refonte progressive de l'interface

Base : sources complètes de la 0.885 validée (durées et paroles en mode Renderer Linux).

## Implémenté
- Nouvelle plage de numéro 0.900, synchronisation via `version.properties`.
- Curseur de redimensionnement de pochettes actif en temps réel (90–250 px) dans les murs Artistes / Albums / Albums d'un artiste. Le réglage est mémorisé par vue dans localStorage et ne relance aucun indexage.
- Recherche contextuelle accessible par loupe : boîte modale et filtrage à la saisie parmi les éléments actuellement affichés, sans modifier les données.
- Premiers styles d'interface : arrondis et proportion légèrement rectangulaire des pochettes.

## Non encore réalisé — à ne pas considérer comme validé
- La composition définitive des deux lignes de commandes et des quatre statistiques ; la première tranche conserve la navigation historique et ajoute les nouveaux contrôles.
- L'écran Lecture en quatre panneaux ; les favoris persistants, états de lecture, options responsive des filtres.
- Validation sur tablette réelle, compilation de l'APK (SDK Android indisponible dans cet environnement).

## Périmètre et précautions
- Les sources des moteurs Python / Java pour le son, USB, SAF et DLNA sont conservées de la base 0.885, hormis les ajouts UI dans le HTML embarqué de `fredplayer_beta510.py`.
- Le filtre de recherche est limité aux éléments chargés et visibles de la vue courante. La fermeture du dialogue laisse le filtrage actif jusqu'au prochain rendu de la vue ou une recherche vide.
- Étape technique de contrôle, pas une version 0.900 finale.
