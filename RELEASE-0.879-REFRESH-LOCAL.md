# Virtuoso Android Beta5.11 APK 0.880 — rafraîchissement local SAF

Base : 0.877 validée.

Correctif volontairement limité au rafraîchissement des bibliothèques locales Android :

- un `LAST_MODIFIED` SAF nul n'est plus considéré comme une preuve que les tags sont inchangés ;
- une erreur de lecture de métadonnées sur une piste n'empêche plus de retirer les fichiers réellement supprimés ;
- une erreur de parcours d'un dossier SAF continue à préserver le cache pour éviter une purge accidentelle ;
- un clic sur Rafraîchir pendant un scan en cours est mémorisé et provoque un second passage à la fin du scan courant ;
- les snapshots dont seul le contenu des métadonnées change peuvent désormais rafraîchir la navigation sans attendre une variation du nombre de pistes.

Aucune modification volontaire du renderer, du moteur audio, de l'USB Direct, du gapless, du SMB ou du service résident 0.878.
