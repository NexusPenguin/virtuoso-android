# Virtuoso Android 0.905 — finition des pochettes

Base : 0.904.

- Liseré de statut des albums : `outline` de 2 px à 1 px, sans toucher aux couleurs ni au calcul des états.
- Petite marge entre la pochette et le titre : 9 px sur les deux murs d’albums.
- Titre sur les murs d’albums limité à deux lignes, tronqué par une ellipse visuelle si nécessaire (`-webkit-line-clamp:2`). La vue Lecture conserve le titre complet.
- Album actif en première position, curseurs et leurs préférences par vue : code inchangé.
- Aucun changement de navigation ou de moteur audio / USB DAC / UPnP / Renderer / Server.
- L’appui long d’agrandissement est volontairement reporté.

Contrôles : syntaxe Python et JavaScript, cohérence de version. Validation visuelle et fonctionnelle sur tablette à effectuer.
