# Virtuoso Android 0.877 — SAF incrémental et publication réseau immédiate

Objectif : rapprocher le comportement Android du MediaServer Linux.

- Le scanner SAF recharge le catalogue précédent et réutilise les métadonnées des fichiers inchangés (URI + taille + date de modification).
- Le catalogue précédent reste disponible pendant le rescan.
- Publication atomique d'un premier snapshot après quelques pistes, puis par lots pendant le scan.
- Les fichiers disparus ne sont retirés qu'après un parcours SAF complet sans erreur ; un support momentanément indisponible ne détruit pas le catalogue.
- Le serveur UPnP lit en priorité le catalogue SAF vivant, sans attendre la copie finale dans le cache FredPlayer.
- `GetSystemUpdateID` et `Browse/UpdateID` évoluent quand le catalogue change ; l'arbre UPnP est invalidé et reconstruit à la demande.
- La navigation FredPlayer reçoit des snapshots SAF espacés pendant le scan, afin que le mur se complète progressivement sans ralentir l'indexation.
- Une bibliothèque en cache est affichée immédiatement puis rescannée en arrière-plan, y compris au redémarrage.
- Le statut de scan expose `reused` et `published` pour le diagnostic des versions de test.

Cette version ne traite volontairement pas encore le bouton « Purger le cache de cette source » : priorité donnée à l'indexation SAF et à la réexposition réseau.
