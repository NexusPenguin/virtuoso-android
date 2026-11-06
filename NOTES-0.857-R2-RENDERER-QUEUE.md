# Virtuoso Android 0.857 — révision 2 (file Renderer)

Correctif ciblé de l'interface Android : en lecture Renderer, un clic sur la pochette du bandeau affiche la file appartenant au Renderer (et non la dernière lecture locale).

- Vue dédiée à la file distante depuis le bandeau existant, sans bouton ajouté.
- Piste courante mise en évidence ; titre, artiste et album.
- Actualisation manuelle ; aucune modification de la file ni du moteur audio.
- Si le contrôleur n'a envoyé qu'une piste, l'interface le signale explicitement.
- Le lecteur local conserve le comportement précédent de retour à sa lecture.
- Version Android reste 0.857, avec suffixe de distribution « R2 » dans l'archive : ne pas confondre avec Linux 5.10.xxx.

Validation statique : Python compile, JS syntax check, 7 tests de non-régression Renderer.
Non validé sur tablette : à tester avec la chaîne EPYC → Virtuoso Android.
