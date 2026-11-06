# Virtuoso Android 0.912 — interface (sources)

Base : 0.911. Moteurs audio, Server, Renderer, USB Direct et endpoints Python inchangés.

- Artistes : tri alphabétique réversible A–Z / Z–A, mémorisé localement ; pilule « Trier » unique avec inversion à gauche, sans flèche de menu à droite.
- Albums : menu de tri et inversion existants conservés.
- Visuel : les deux réglages visibles dès l'ouverture ; curseur de forme vertical à droite de son libellé ; couleurs distinctes rose et cyan.
- Recherche : entrée valide le filtrage des cartes visibles sans réinitialisation ; recherche conservée lors du rafraîchissement de la vue et effacée lors d'un changement explicite entre Artistes et Albums ; loupe recentrée.
- Pilule Artistes/Albums : mécanique tactile préservée. Rafraîchissement de la surbrillance après mise en page ; à confirmer sur tablette, notamment « Tous les albums ».

## Recette Xiaomi Pad 6S Pro
1. Vue Artistes : inverser plusieurs fois A/Z et tester une recherche avec Entrée.
2. Vue Albums : valider surbrillance, glissement, choix Alpha/Chrono, inversion du sens et recherche.
3. Menu Visuel : deux curseurs visibles immédiatement, couleurs distinctes, réglage de ratio à droite et mémorisation indépendante par vue.
4. Tester une sortie/reprise du Renderer via le Controller Linux pour vérifier l'absence de régression.

Validation : syntaxe JavaScript et Python vérifiée ; APK non compilé ; tests tactiles et comportement réels non vérifiés.
