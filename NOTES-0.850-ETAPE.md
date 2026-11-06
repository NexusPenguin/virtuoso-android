# Virtuoso Android 0.850 — sources candidates à compiler

Version de travail basée sur 0.849 (validée en écoute par l'utilisateur). **Il ne s'agit PAS d'un APK compilé ni d'une version validée sur DAC.** Conserver la 0.849 comme version de référence et de repli.

## Changements codés

- Sous la pochette : 4 boutons sans légende, dans cet ordre : Qualité audio, Cast, VU-mètres, Infos techniques.
- Fenêtre Qualité audio sur le modèle de Cast : Moteur Android / Moteur Virtuoso ; description en seconde ligne, petite et italique ; sélection persistante.
- Désactivation mutuelle des commandes Qualité pendant Cast distant et Cast avec moteur Virtuoso. Retour possible à Android par la fenêtre Qualité.
- Séparation du moteur USB et du MediaRenderer ; refus des appels réseau pour la sélection USB.
- Raccordement du moteur Java de 0.849 à la file de FLAC **locaux** sélectionnée dans la bibliothèque, en utilisant leurs URI SAF persistantes. Formats acceptés : FLAC stéréo 16/24 bits à 44,1 / 48 / 88,2 / 96 / 192 kHz selon les capacités du DAC.
- Commandes natives Lecture, Pause/Reprise, Piste suivante/précédente, Arrêt. Pause au niveau du packetizer USB sans modifier les échantillons ; la session USB reste réservée pendant la pause. Réglage d'horloge à chaque piste ; libération USB après arrêt/fin de file.
- Volume numérique de sortie native fixé à 0 dB et commande de volume Android désactivée dans ce mode.
- Réglages > Lecture > « Tester mon DAC USB », utilisant le diagnostic déjà existant ; aucune suppression des options techniques.
- Numérotation 0.850 et chemin APK attendu à la racine du répertoire de compilation.

## Limites connues et vérifications indispensables

- **Aucune compilation Android complète** dans cet environnement : SDK Android absent ; il faut compiler sur la machine de référence avec son SDK/NDK/CMake et Java 17.
- **Aucune validation sonore USB réelle** sur un DAC : l'utilisateur devra tester et relever les journaux en cas d'échec.
- Le moteur USB intégré est pour l'instant limité aux FLAC provenant de la source Locale. SMB, UPnP et autres codecs restent sur le moteur Android / Cast. Si une file contient un format incompatible, Virtuoso refuse explicitement son démarrage.
- Le gapless continu et le seek natif ne font pas partie de 0.850 ; les changements de piste passent encore par la fin/relance du transport avec possible coupure. La position durant le décodage reste estimative.
- L'intégrité bit-perfect de bout en bout n'est **pas encore prouvée** par les tests matériels.
- Si plusieurs DAC USB sont autorisés, sélection requise dans le diagnostic avant la lecture ; une autorisation Android peut être nécessaire.
- Tester impérativement arrêt/reprise, permission refusée, DAC débranché, changement de moteur, fréquence mixte, Cast, retour audio Android et absence de régression de Diag & Dev.

## Tests disponibles exécutés

- 24 tests unitaires Python réussis (dont nouvelles vérifications du routage natif simulé).
- Analyse syntaxique Python et JavaScript effectuée.
- Test natif de conservation des échantillons PCM24 (packer) réussi sur compilateur Linux hôte.
- Contrôle syntaxique du moteur ISO C++ réussi (compilateur Linux hôte).
- Java analysé syntaxiquement par javac, mais ses dépendances Android sont absentes : **ce n'est pas une compilation Java réussie**.

Commande habituelle : `./build-apk.sh` depuis le dossier `virt850`, en conservant la chaîne Gradle 8.13, NDK et CMake existante.
