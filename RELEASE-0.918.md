# Virtuoso Android 0.918 — Recherche Albums en direct

Base 0.917. La vue Albums affiche maintenant les résultats au fur et à mesure de la saisie dans le dialogue de recherche, comme la vue Artistes.

La recherche conserve son filtrage de `albumRows` (titre d’album et artiste, casse et accents ignorés) et sa confirmation à Entrée. Pour préserver la fluidité lorsque la bibliothèque contient beaucoup de pochettes, l’affichage est différé de 120 ms après la dernière touche.

**Périmètre strict** : seul le déclenchement du rendu de la recherche change. La pilule, le menu Visuel, le tri, les vues Lecture, le moteur audio, UPnP, DLNA, gapless et USB ne sont pas modifiés.

Vérifications statiques effectuées ; compilation et recette Android à effectuer.
