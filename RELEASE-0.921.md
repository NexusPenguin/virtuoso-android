# Virtuoso Android 0.921 — Première passe interface Lecture

Base 0.920. Refonte **visuelle, ciblée sur le lecteur en paysage large** : panneaux d’en-tête, zones gauche/droite, barre de navigation dédiée, texte des commandes sous pochette, bandeau de lecture maintenu.

Aucun moteur audio, appel réseau, service Android, catalogue, USB DAC, Renderer ou mécanisme de lecture modifié. Les commandes existantes conservent leurs gestionnaires JS. La lecture en portrait et la vue Pochettes ne sont pas redessinées.

Cette version pose la structure graphique ; la navigation contextuelle du petit mur de pochettes de l’artiste reste à venir dans une étape séparée.

Contrôles : syntaxe statique et cohérence de package uniquement. Compilation APK et recette tactile sur la tablette non réalisées ici.
