### Mesure complémentaire — assemblage local (13 novembre 2026)
- **Assemblage de la couture en local : environ 3 à 4 secondes**, d'après les observations de l'utilisateur.
- **Depuis le serveur CA1000T en UPnP/DLNA (débit plafonné à ≈ 3 Mo/s) : environ 10 secondes avant le démarrage de la lecture** pour un album d'environ 1 h 30 en FLAC 24/96.
- **Attention : ce sont deux repères distincts**, pas nécessairement des temps à additionner. Le temps exact de réseau, buffering, assemblage et décodage n'a pas été isolé par instrumentation ; ne pas en déduire un différentiel précis dû au seul réseau.
- Conserver le buffering progressif et le message de préparation du Stitch ; aucun changement de code n'est demandé.

# Mise à jour prioritaire — Virtuoso GitHub Part 2 — 13 novembre 2026

## Choix audio confirmé — 13 novembre 2026 (complément de passation)

**Gapless Stitch progressif = mécanisme actif de référence.** Le gapless natif a été mis de côté après des essais infructueux ; ne pas le modifier ou le réactiver sans accord. Le Stitch exploite un **buffer** qui permet de commencer à jouer le FLAC assemblé **avant sa génération complète**. D'après les tests utilisateur : **≈ 10 s** de préparation pour un album **≈ 1 h 30, FLAC 24/96**, durée jugée acceptable avec le **message de préparation du gapless** affiché. Ce chiffre est une observation, non un engagement de performances toutes configurations. Lors de la PR #10 et des prochaines APK, préserver démarrage progressif, lecture Stitch continue et indication de préparation ; pas de critères de recette du gapless natif.



> **Checkpoint actuel : [Issue #2](https://github.com/NexusPenguin/virtuoso-android/issues/2).** Cette section remplace les priorités anciennes indiquées dans le document historique ci-dessous. Donner priorité aux *derniers* échanges de la séance précédente, surtout ceux du 12 novembre ; ne pas reprendre aveuglément la priorité du 11 novembre.

### Précision du contexte de mesure — 13 novembre 2026
**Le délai observé d'environ 10 secondes** pour démarrer le Stitch progressif d'un album d'environ **1 h 30 en FLAC 24 bits / 96 kHz** concerne des **sources musicales servies par le CA1000T via le réseau UPnP/DLNA**. Le débit de transfert constaté par l'utilisateur sur cette source est **plafonné à environ 3 Mo/s** (mégaoctets par seconde). Ce délai est donc encourageant **dans cette configuration réseau contrainte**, et non une mesure sur source locale ou réseau rapide. Ne pas généraliser à toutes les sources ou promettre une amélioration sans tests. Un message signale la préparation du gapless pendant l'attente.

## État distant contrôlé
| Branche | Commit | Version | versionCode |
| --- | --- | --- | --- |
| `main` | `b55f7d85` | 0.954 | 51188 |
| `dev` (avant cette mise à jour du journal) | `af97a20f` | 0.961 | 51195 |
| `wip/phone-landscape` | `8893de04` | 0.965-10 | 51215 |
| `backup/gapless-0.961-4-protected` | référence protégée | 0.961-4 (nom de branche) | à vérifier |

Sept branches au total ; branches historiques `feature/*` et `experiment/*` à préserver/auditer, sans suppression automatique. `main...dev` divergentes, 22 commits d'avance et 1 en retard côté dev avant cet ajout documentaire ; aucune GitHub Release publiée. Le disque local n'est pas inspecté.

## Décisions / tests les plus récents
1. **Validé sur appareil :** le correctif `c6c56443` de 0.965-10 rétablit automatiquement le paysage à la rotation du téléphone. L'utilisateur a confirmé : « Cela fonctionne ». Préserver cet acquis ; voir [#3](https://github.com/NexusPenguin/virtuoso-android/issues/3).
2. **Constaté par l'utilisateur, cause non prouvée :** pochettes plus lentes sur **bibliothèque UPnP/DLNA** en 0.965-10 que 0.961-4, même bibliothèque scannée, notamment en ouvrant les albums d'un artiste. [#8](https://github.com/NexusPenguin/virtuoso-android/issues/8).
3. **Constaté sur les DEUX versions, cause non prouvée :** interface partiellement bloquée / fonctions indisponibles pendant le chargement de bibliothèque UPnP/DLNA. [#9](https://github.com/NexusPenguin/virtuoso-android/issues/9).
4. La comparaison distante 0.961-4 protégée → 0.965-10 recense 40 commits et touche `MainActivity.java`, `fredplayer_beta510.py`, `version.properties` ; **ne démontre pas** un défaut précis du cache.

## Prochaine action exacte
**Audit en lecture seule du code de gestion des pochettes et de la synchronisation du scan UPnP/DLNA entre 0.961-4 et 0.965-10**. Relever ensuite sur même appareil/source/réseau des délais d'affichage (bibliothèque déjà indexée) et isoler dans un test distinct le blocage pendant scan. **Pas de correction, pas d'APK nouvelle ni de version 0.965-11 décidée** sans accord préalable. Les sujets portrait [#4](https://github.com/NexusPenguin/virtuoso-android/issues/4), [#7](https://github.com/NexusPenguin/virtuoso-android/issues/7), finitions paysage [#3](https://github.com/NexusPenguin/virtuoso-android/issues/3) et intégration [#5](https://github.com/NexusPenguin/virtuoso-android/issues/5) restent suivis.

## Interdictions
Aucune branche ni merge ; aucune modification de code sans autorisation ; **gapless natif absolument intouchable sans validation explicite** ; aucune opération effaçant du travail local. Pendant toute discussion Virtuoso, proposer une passation avant perte du contexte : dernière décision, test, correction validée/rejetée, travail inachevé et action suivante, pas un résumé général.

---

## Archive du journal précédent (11 novembre 2026 — les anciennes priorités immédiates ci-dessous sont dépassées)

# Virtuoso Android — État du projet (archive du 11/11)

> **Dernière mise à jour : 2026-11-11.**
> Point d'entrée pour **chaque nouvelle conversation** Virtuoso. Lire d'abord [la passation permanente (#2)](https://github.com/NexusPenguin/virtuoso-android/issues/2), puis les Issues ouvertes, puis les commits/versions réels des deux branches.
> **Attention :** ce document n'est pas un inventaire du disque local ni une garantie que les APK discutées ont été poussées.

## Convention impérative des branches (validée le 11 novembre 2026)

Structure autorisée :
- `main` : versions globalement validées et figées.
- `dev` : intégration des chantiers terminés et validés.
- `wip/<nom-du-chantier>` : branches temporaires consacrées chacune à un chantier, créées pour les travaux non encore intégrés à `dev`.

**Rien d'autre.** Pas de branche `feature/*`, `dev-* `, `dev/*` ou de nom de branche incorporant un numéro de version. Les numéros 0.965-1, 0.965-2, etc. appartiennent aux commits/APK, non aux noms de branche. Quand un chantier est terminé et vérifié, fusionner sa `wip/*` dans `dev` après accord utilisateur ; ne fusionner `dev` dans `main` qu'après validation globale explicite. Les anciennes branches hors convention doivent être **auditées et sécurisées avant toute éventuelle suppression**, jamais supprimées par application automatique de cette règle. Le nom `wip/phone-landscape` correspond au chantier actuel.

## 1. Règles de fonctionnement

- `main` : versions testées et **validées** ; `dev` : **unique** branche de développement.
- Ne créer aucune branche supplémentaire ; ne jamais fusionner vers `main` sans accord explicite.
- **Un numéro par APK** : version affichée explicite et Android `versionCode` strictement croissant et non réutilisé.
- **Préservation absolue du gapless natif.** Ne pas retoucher le moteur audio lors de corrections visuelles ; tester toute régression avant validation.
- Ne pas faire de `pull`, `reset`, `clean`, `merge` ou réécriture de fichiers susceptible de perdre le travail local sans inspection et sécurisation.
- Énoncer la provenance de chaque assertion : **GitHub vérifié / test appareil / conversation / à confirmer**.

## 2. État distant vérifié le 11 novembre 2026

| Référence | SHA court | Version (version.properties) | versionCode |
| --- | --- | --- | --- |
| `main` (référence validée) | `b55f7d85` | `0.954` | `51188` |
| `dev` (développement distant) | `08a63669` | `0.961` | `51195` |

- Merge PR #1 (version 0.954) dans `main`.
- Comparaison distante `main...dev` : branches **divergées** ; `dev` 20 commits en avance et 1 en retard (commit de merge présent dans `main`).
- Diff observé : `app/src/main/python/fredplayer_beta510.py`, `app/src/main/java/fr/fredbottaro/ultimateaudio/MainActivity.java`, `app/build.gradle`, `build-apk.sh`, `version.properties`.
- Sur `dev`, le build vérifie la synchronisation de version (`sync_version.py --check`) ; sur `main`, il utilise `--sync`.
- Le dernier commit distant de `dev` concerne la disposition paysage compacte et les libellés « Plus », « Rendu », « Cast ».
- **État local non examiné** : impossible de déterminer les fichiers non commités/commits non poussés depuis la seule connexion GitHub.

## 3. Historique récent issu des conversations — NON confirmé sur le dépôt distant

- 0.961-4 : évoquée comme référence fonctionnelle du **gapless natif** ; vérifier le code/les APK sur machine.
- 0.963-1 : version paysage citée dans nos échanges ; présence locale à confirmer.
- 0.965 : adaptation portrait de la vue Album, sans lecture déclenchée par la navigation.
- 0.965-1 : réorganisation de la vue Lecture portrait ; historique mentionnant `versionCode=51206`, à **vérifier** et ne pas attribuer au dépôt distant.
- 0.965-2 : **travail projeté** sur la Discographie, voir Issue #4.

**Ne jamais inventer ni réutiliser une version de build en supposant que cette liste est exhaustive.**

## 4. Priorité immédiate et prochain geste exact

**Terminer le mode paysage sur téléphone** — [Issue #3](https://github.com/NexusPenguin/virtuoso-android/issues/3).

Derniers points discutés :
- Bandeau inférieur paraissant toujours plus haut que **72 px** ; déterminer s'il s'agit de px CSS, dp ou pixels physiques avant d'ajuster.
- Modifier/harmoniser la pilule « Plus » en bas selon la dernière référence visuelle validée.
- Préserver le gain de place dans le bandeau supérieur, apprécié lors des derniers tests.

**Point de reprise :** examiner la capture / la version locale exacte de l'interface paysage et les derniers réglages validés. Ne pas conclure à partir d'une capture portrait non contextualisée qu'il s'agit d'une ancienne APK.

## 5. Backlog actif

- [#2 — Passation permanente et état courant](https://github.com/NexusPenguin/virtuoso-android/issues/2)
- [#3 — Finaliser l'interface paysage téléphone](https://github.com/NexusPenguin/virtuoso-android/issues/3) — priorité actuelle
- [#4 — Android 0.965-2 : Discographie portrait](https://github.com/NexusPenguin/virtuoso-android/issues/4) — à reprendre à partir de la bonne base
- [#5 — Consolider dev/local et figer sur main](https://github.com/NexusPenguin/virtuoso-android/issues/5) — après recette

## 6. Stratégie de consolidation validée

1. Terminer les ajustements paysage.
2. Auditer l'état local avec `git status --short --branch`, `git branch -avv`, `git log --all -15 --date=short --format='%h %ad %d %s'` et `cat version.properties` ; sécuriser toute modification non commitée.
3. Restaurer/consolider sur `dev` toutes les modifications **réellement validées**, en résolvant proprement la divergence avec `main`.
4. Tester l'interface, le gapless natif, lecture normale, USB et DLNA/UPnP.
5. Proposer une PR `dev` vers `main`. **Attendre l'autorisation explicite** avant le merge.

## 7. Méthode de passation

À la fin de chaque séance majeure ou lorsque la discussion devient longue :
1. Mettre à jour **en premier** l'Issue #2 avec les **dernières décisions** et la **prochaine action concrète** ; ne pas écraser les incertitudes.
2. Mettre à jour l'Issue fonctionnelle concernée (#3, #4, #5 ou une nouvelle si nécessaire).
3. Actualiser ce journal **sur dev seulement** pour la synthèse ; ne pas multiplier les commits à chaque message.
4. En début de nouvelle conversation : lire **#2, ce document, les Issues actives, les versions et commits**, puis présenter le point de reprise **avant de modifier le code**.

> **Rappel :** GitHub Issues enregistre les décisions ; seul un commit/push ou une sauvegarde adaptée enregistre effectivement le code local.
