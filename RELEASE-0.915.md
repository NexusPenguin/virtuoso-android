# Virtuoso Android 0.915 — Pilule : Tous les albums

Base : 0.914. **Modification strictement limitée à la surbrillance** des deux boutons de navigation.

## Diagnostic et mesure ciblée

Le mur des albums d’un artiste utilise `view='albums'`, avec surbrillance correcte.
Le mur « Tous les albums » utilise `view='allalbums'` et ajoute `body.fp-all-albums-view`.
Les deux vues empruntent le même code de rendu et le même glisseur, mais la surbrillance globale reste absente à l'usage.

- En `fp-all-albums-view`, la couleur de fond d’**Albums** est garantie par une règle CSS explicite sur la classe de vue de `body`, indépendante de la géométrie du glisseur et de la cadence de rafraîchissement du DOM.
- La couleur d’**Artistes** est neutralisée dans cette seule vue.
- `virtLibraryTools()` insère immédiatement le bon état `virt-selected` et `aria-pressed` dans son HTML initial, avant le rappel de `virtPaintPill()`.
- Le glissement tactile, le changement de vue au relâchement et la surbrillance dans les albums d’un artiste restent inchangés.
- Ni la recherche, ni Visuel, ni le tri, ni les moteurs, ni Server/Renderer ne sont modifiés.

Ces modifications constituent une mesure ciblée sur un symptôme observé ; l’origine précise du comportement CSS sur tablette n’est pas établie sans journal du navigateur WebView.

Validation de syntaxe statique seulement ; compilation APK et recette tablette à effectuer.
