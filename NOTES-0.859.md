# Virtuoso Android 0.859 — Renderer : intégration de la file reçue

- Correction de la grille des lignes : cinq cellules comme la vue album existante, ce qui rend les titres lisibles.
- Pochette prioritairement issue de la lecture en cours, avec repli sur celle de la file.
- Réutilisation des styles et du défilement de la vue album.
- Métadonnées DIDL transmises sans la troncature accidentelle à 1024 caractères (limite 8192).
- Mise à jour des références de version du lecteur et de Gradle.
- Commandes Renderer et moteur audio inchangés.

À valider sur tablette : pochette, titres, durées éventuellement connues, sélection des pistes, Play/Pause et lecture locale. Les durées absentes du serveur restent indiquées « — ».
