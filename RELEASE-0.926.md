# Virtuoso Android 0.926 — Un seul bandeau Virtuoso

Base éprouvée : 0.922 (0.924 écartée). Les archives historiques restent intactes.

- Un unique composant de navigation **persistant dans le DOM**, en dehors de `#content`, affiché aussi bien dans les vues Artistes/Albums que Lecture.
- Pour cette première étape, le seul contrôle visible est **Virtuoso ▾** avec un V stylisé et le sélecteur de bibliothèques existant, sans duplication.
- Ancien bandeau de la vue Pochettes simplement masqué (logique Artistes/Albums et surbrillance de la 0.915 préservées dans les sources pour la prochaine étape).
- Ancienne navigation de Lecture supprimée du rendu. Le panneau d'en-tête de l'artiste reste sous le bandeau, sans second menu source.
- Aucune nouvelle commande, aucun changement de moteur audio ou de serveur.

**À tester** : le bandeau unique et son menu dans les deux vues ; retour à la bibliothèque ; absence de doublon ; rendu de l'artiste et de l'album. Le bandeau ne contient volontairement pas la pilule, la recherche ou le tri à ce stade.

Contrôles statiques uniquement : la compilation sur Android reste à faire.
