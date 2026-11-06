# Virtuoso Android 0.876 — test indexation SAF R9

Base : 0.875 version unifiée. Correctif ciblé uniquement.

- Cache local vide : au prochain choix du dossier ou redémarrage, force un scan SAF au lieu de réactiver indéfiniment un catalogue sans pistes.
- Rapport du nombre de pistes/fichiers/erreurs dans la sortie de diagnostic.
- Erreurs SAF des dossiers et métadonnées affichées dans le journal Android (tag VirtuosoLocal), ainsi que le dernier message dans l’état du scanner.
- Aucune suppression de données, aucune modification du Renderer et du moteur audio.

**Test R9** : installer l'APK issue de ces sources, sélectionner à nouveau le dossier FLAC sur le disque USB et consulter les artistes/albums après le scan. Si vide, relever les champs du diagnostic de scan (`errors`, `error`, `files_seen`, `audio_seen`) si disponibles.

Livraison : sources, pas d'APK précompilée (SDK Android non disponible dans cet environnement).
