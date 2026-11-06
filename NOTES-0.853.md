# Virtuoso 0.853 — candidate sources

- FLAC DLNA : reconnaissance via protocolInfo, MIME, codec, extension de l’URL ; n’exige plus une extension dans le titre.
- Paroles : réponses asynchrones filtrées par génération de requête, échecs transitoires retentés, cache négatif ignoré.
- Paroles externes : noms homologues `.lrc` puis `.txt` accessibles en fichier direct ou URL HTTP explicitement nommée. **Limite :** les dossiers Android SAF `content://`, partages SMB et URL DLNA opaques n’exposent pas automatiquement les fichiers voisins ; un pont d’accès dédié sera nécessaire. Pas de promesse de couverture complète sur ces sources.
- Aucun changement intentionnel au décodeur FLAC ou transport USB.
- Non compilée sur SDK Android ; DAC non testé. Conserver 0.851 / 0.852.
