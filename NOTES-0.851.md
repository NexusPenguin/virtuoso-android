# Virtuoso 0.851 — Rétablissement de Locale

- Réglages : accès direct à « Locale ».
- Locale : deux actions explicites « Choisir les dossiers » (SAF Android existant) et « Sélectionner la bibliothèque locale » (réactivation de la dernière source locale mémorisée).
- L’activation utilise l’endpoint existant /api/source-reactivate sans modifier le moteur audio ni forcer une nouvelle sélection de dossier.
- Les bibliothèques enregistrées et les options de partage UPnP demeurent en place.
- En absence de bibliothèque mémorisée, un message d’erreur est affiché.
- APK Android non compilé dans cet environnement ; sources candidates seulement.
