# Virtuoso 0.848 — décodage FLAC natif PCM24

- Ajout de dr_flac 0.13.4 dans la bibliothèque C++ existante.
- FLAC 24 bits stéréo décodé par blocs de 4096 trames au format PCM24 little-endian.
- Passage par les fichiers temporaires privés existants ; ce n’est **pas encore** un flux sans fichiers temporaires, ni un gapless continu.
- Le chemin FLAC 16 bits et les autres décodeurs Android sont conservés.
- Les taux hors liste, les fichiers non 24 bits/stéréo ou les échecs de décodage sont refusés explicitement.
- Le flux passe ensuite dans le transport USB PCM24 existant.
- Le lecteur principal, l’arrêt piste/album et les rapports automatiques ne sont pas corrigés dans ce jalon.
- Compilation Android complète et test sur DAC restent à effectuer.
