# Virtuoso Android 0.913 — Interface : affinements et recherche Albums

Base : 0.912. Moteurs audio/Renderer/Server/USB Direct inchangés.

- Pilule Artistes/Albums : coordonnées de la surbrillance calculées sur la géométrie locale des boutons (`offsetLeft`), sans modifier les handlers du glissement tactile ni la navigation *on release*.
- Recherche dans Albums : filtrage sur les métadonnées complètes chargées en mémoire (`albumRows`), en modes Tous les albums, Albums d’un artiste, mur/liste et genres, plutôt que dépendre du rendu visuel.
- Visuel : curseur horizontal raccourci sur la droite ; curseur vertical remonté.

À valider sur Xiaomi Pad 6S Pro : surbrillance Albums, recherche en vue Tous les albums et vue Albums d’un artiste, ouverture des résultats, tri, glissement, curseurs et Controller Linux. Tests statiques seuls avant compilation APK.
