# Virtuoso Android 0.927 — Pilule réintégrée dans le bandeau unique

Base **0.926 validée**. Modifications limitées au bandeau persistant commun Pochettes / Lecture.

- Séparateur fin immédiatement après « Virtuoso ▾ ».
- Pilule **Artistes / Albums** copiée avec sa structure et ses commandes depuis la version validée 0.915, avec les classes de style validées 0.914/0.915.
- Même glissement tactile (navigation au relâchement), même menu « Artistes / Artistes de l’album ».
- Dans la barre commune, **Albums** mène au mur **Tous les albums**, y compris depuis Lecture ; **Artistes** mène au mur Artistes. Les anciens contrôles restent dans le code sans être visibles.
- Surbrillance mise à jour dès le changement de vue : cas `artists`, `albums`, `allalbums`, `album`.
- La barre reste un **seul élément DOM** ; rien d'autre ajouté (pas de Réglages, Recherche, Visuel, deuxième ligne).
- Pas de modification des moteurs audio, bibliothèques, Server, Renderer, DAC, ni des panneaux de Lecture.

Tests sur tablette recommandés : (1) pilule visible identiquement en Pochettes et Lecture ; (2) Artistes → Tous les albums par appui et glissement ; (3) surbrillance Albums ; (4) second appui sur Artistes ouvrant son sous-menu ; (5) menu Virtuoso toujours fonctionnel.

Contrôles statiques effectués. APK non compilé ni installé dans cet environnement.
