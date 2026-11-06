# Virtuoso Android 0.916 — Visuel simplifié

Base : 0.915. **Modification strictement limitée au menu "Visuel"**.

## Objectif

Abandonner le curseur vertical devenu peu convaincant visuellement et le remplacer par une présentation plus simple et plus claire.

## Modifications

- Le menu **Visuel** affiche désormais **deux curseurs horizontaux superposés**.
- **Taille des pochettes** reste le premier réglage.
- **Apparence des pochettes** devient le second réglage, placé juste en dessous.
- Les couleurs différenciées sont conservées :
  - rose pour **Taille des pochettes** ;
  - cyan pour **Apparence des pochettes**.
- La logique existante est conservée :
  - mêmes fonctions JavaScript ;
  - mêmes valeurs ;
  - même mémorisation indépendante par vue.

## Hors périmètre

- Pilule Artistes / Albums : inchangée.
- Recherche Albums : inchangée.
- Tri : inchangé.
- Moteurs audio, Server, Renderer, USB DAC : inchangés.

Validation de syntaxe statique seulement ; compilation APK et recette tablette à effectuer.
