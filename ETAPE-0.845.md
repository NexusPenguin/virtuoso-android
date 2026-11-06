# Virtuoso Android 0.845 — travail préparatoire, PAS une version à installer

## Ce qui a été effectivement implémenté

- Convertisseur de PCM24 signé intercalé little-endian vers les conteneurs USB PCM32 (`pcm24_packer.*`).
- Les 24 bits significatifs sont conservés, sans attenuation : conversion [octet0, octet1, octet2] en [0, octet0, octet1, octet2].
- Test natif des cas silence, maximum positif, minimum négatif, -1, taille mal formée.

## Ce qui n'est PAS implémenté

- Le décodeur Android MediaCodec de 0.844 produit encore du PCM16 et n'alimente pas ce nouveau convertisseur.
- Aucun raccordement du nouveau moteur USB à l'interface du lecteur.
- Aucun gapless. La 0.844 ferme/réinitialise le transfert pour chaque piste.
- Aucun APK 0.845 compilé. Aucune validation DAC du PCM24.

## Architecture cible (ordre des travaux)

1. Décodage réellement 24 bits, avec vérification du format effectivement renvoyé par MediaCodec (qui peut varier selon l'appareil). Interdire toute étiquette bit-perfect si le décodeur ne livre que 16 bits.
2. Session de lecture USB persistante, gestion des états/arrêt/pause, et file de blocs PCM bornée en mémoire.
3. Préparation anticipée de la piste suivante, aucune clôture des URB et aucune insertion de silence pour des formats identiques.
4. Branchement des commandes du lecteur principal sur la session USB et sortie « DAC USB exclusif » dans Destination.
5. Transitions entre fréquences avec reconfiguration explicite et diagnostic ; ne pas promettre de gapless pour ces transitions.
6. Tests sur le DAC et lecture de Live After Death pistes 1->2.

## Contrat de non-régression

Le socle compilable 0.844 buildfix2, build-apk.sh, paramètres Gradle/NDK/CMake, ainsi que les mécanismes de restitution du DAC restent intacts.

## Lancer le test natif autonome

```sh
c++ -std=c++17 -Wall -Wextra -Werror app/src/main/cpp/pcm24_packer.cpp tests/native/test_pcm24_packer.cpp -o /tmp/virtuoso-pcm24-test
/tmp/virtuoso-pcm24-test
```

## Mise à jour du 18 octobre : jalon de liaison native

Le module `pcm24_packer.cpp` est désormais inclus dans la bibliothèque native par CMake.
Cela **ne signifie pas** que le décodage ou le transport USB utilisent déjà du PCM24 :
le câblage de MediaCodec, de la session native et de l’interface graphique reste à réaliser.
Ce jalon évite une omission de liaison à la prochaine étape et ne modifie ni
Gradle ni le script de compilation de référence.


## Jalon 2 — Diagnostic PCM24

Ajout dans Diag & Dev du bouton « Vérifier le convertisseur PCM24 ». Il appelle l’API locale `/api/usb/pcm24-integrity`, qui lance via JNI un test avec sept vecteurs PCM24 synthétiques, dont des valeurs négatives et des bits faibles non nuls. La comparaison contrôle leur empaquetage en conteneurs PCM32. Aucun paquet USB n’est émis par ce test.

**Limite explicite** : ce test ne couvre ni le décodeur FLAC utilisé pour la musique ni le flux isochrone réellement envoyé au DAC. `bit_perfect_verified` reste `false`. Le raccordement au lecteur principal, le PCM24 effectif et le gapless restent à réaliser.
