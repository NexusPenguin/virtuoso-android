# Virtuoso Android 0.904 — Liserés et album en lecture

Base : 0.903, curseurs de taille et de proportions inchangés.

- Liseré discret gris : aucune écoute enregistrée dans l'historique disponible.
- Liseré discret vert : au moins une écoute comptabilisée pour un morceau associé à l'album ; cela ne signifie PAS que l'album a été joué intégralement.
- Liseré rose : album actuellement en lecture.
- Album actif remonté visuellement en premier dans la grille correspondante, sans modifier le classement interne ni la file de lecture.
- Si l'historique est indisponible, aucun état « jamais écouté » n'est inventé.
- Le suivi reprend l'historique déjà enregistré par Virtuoso ; aucune réindexation.

Notes : les correspondances historiques se fondent sur les tags album / artiste disponibles ; des éditions homonymes pourraient partager l'indicateur « écoute enregistrée » quand les tags sont identiques. Une future version pourra exploiter des identifiants d'album persistants plus fins. Les groupes de genres gardent leur séparation : un album actif remonte dans son groupe, pas au-dessus des sections.

Tests statiques : compilation syntaxique Python, contrôle de syntaxe JavaScript, sync_version --check. Pas de compilation APK ni de validation sur tablette.
