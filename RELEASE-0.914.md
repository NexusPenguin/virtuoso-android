# Virtuoso Android 0.914 — Stabilisation de la surbrillance Artistes / Albums

Base : 0.913. Correction **exclusive** de la pilule de navigation.

## Diagnostic

La règle CSS 0.910 forçait `background:none!important` sur les deux boutons. L'état actif ne possédait donc **aucun fond de repli**, même quand `virt-selected` et `aria-pressed` étaient correctement mis à jour : tout reposait sur le positionnement du `virt-pill-glider` flottant. Les précédentes tentatives de correction des coordonnées ne réglaient pas cette fragilité.

## Correction

- Lorsqu'il n'y a **pas** de glissement, l'état `.virt-selected` colore directement le bouton Artistes ou Albums. Cela ne dépend plus de la largeur ni des coordonnées du glider.
- Durant un glissement uniquement, le glider redevient visible et accompagne le doigt. Il disparaît au relâchement ou à l'annulation.
- Les fonctions de navigation existantes, les seuils du geste et son déclenchement *on release* sont conservés.
- Aucun changement dans Recherche, Visuel, Trier, Server, Renderer ou moteurs audio.

## Vérification sur la Xiaomi Pad 6S Pro

1. Artistes : fond rose visible ; Albums : fond rose visible après un appui simple.
2. Aller de Artistes à Albums par glissement : fond mobile suivant le doigt ; le changement de vue n'intervient qu'au relâchement.
3. Retours et changements rapides, « Tous les albums » et « Albums d'un artiste ».
4. Les autres fonctions de la 0.913 doivent rester inchangées.

Validation statique uniquement : compilation APK et validation tactile à faire sur tablette.
