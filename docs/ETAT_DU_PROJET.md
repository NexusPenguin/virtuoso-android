# Virtuoso Android — État du projet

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
