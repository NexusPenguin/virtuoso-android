# Virtuoso Android 0.917 — Recherche Albums

Base : **0.916**, avec pilule Artistes/Albums et menu Visuel validés.

## Correction ciblée

- La recherche en vue Albums porte sur les **données** (`albumRows`) avant le rendu des pochettes, au lieu de masquer les cartes après création.
- Fonctionne pour les deux types de vue : `allalbums` (Tous les albums), `albums` (albums d’un artiste).
- Conserve le tri, son sens, la liste/le mur et le regroupement par genres.
- Recherche insensible à la casse et aux accents, sur titre et nom d'artiste.
- Une requête vide restaure toutes les pochettes ; une recherche sans résultat affiche « Aucun album trouvé ».
- La recherche Artistes reste inchangée et continue de filtrer pendant la saisie.
- Aucune modification à la pilule, au menu Visuel, au moteur audio, à Server/Renderer, à USB DAC ou au gapless.

Tests statiques Python/JavaScript seulement ; compilation et recette sur tablette à effectuer.
