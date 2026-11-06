# Virtuoso Android 0.881 — restauration du service résident

## Changements
- Rétablissement du `VirtuosoResidentService` perdu entre 0.878 et 0.880.
- Service démarré depuis `MainActivity`, avec `START_STICKY`, notification continue et `PARTIAL_WAKE_LOCK`.
- Promotion en service de premier plan immédiatement à sa création, avant l’acquisition des verrous.
- Aucune modification de la gestion USB, de SAF, des modes de lecture ou du moteur Python de 0.880 USB REV1.
- Suppression de l’initialisation Python supplémentaire dans le service résident : le démarrage du serveur reste confié à MainActivity, pour éviter une course entre les deux.
- `versionCode=51130`, version affichée 0.881.

## Important
Les notifications peuvent être masquées par Android 13+ si l'autorisation n’est pas accordée, indépendamment du statut du service. `START_STICKY` ne garantit pas la survie contre les restrictions constructeur. Le service résident garde un verrou CPU permanent tant qu’il fonctionne, ce qui consomme davantage de batterie ; usage prévu : tablette branchée.

## Vérification à faire sur l'appareil
1. Installer sur la 0.880 (ne pas effacer les données de l’application).
2. Vérifier la présence de « Virtuoso actif » dans les notifications / services actifs.
3. Écouter écran éteint > 60 min puis > 90 min en lecture normale et Gapless.
4. Vérifier reprise de lecture, DAC USB, indexation SAF, rendu local et télécommande UPnP.
5. Tester mise en arrière-plan avec FTP sans perte de session DAC.

**Statut** : sources corrigées et tests statiques ; APK et comportement sur tablette non validés dans cet environnement.
