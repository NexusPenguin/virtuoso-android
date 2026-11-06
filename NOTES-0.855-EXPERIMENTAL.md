# Virtuoso 0.855 — expérimental, sources uniquement

## Objectif
Démarrage USB FLAC sans attendre le décodage PCM intégral, sur la base 0.854. Seek volontairement reporté.

## Modifications effectives
- FLAC : lecture des métadonnées via dr_flac avant décodage, en conservant la durée intégrale.
- Un fil producteur écrit le PCM au fur et à mesure ; chaque bloc est flushé.
- Un prébuffer d’une seconde précède le premier transfert USB.
- Les transports isochrones USB PCM16 et PCM24 lisent les données à mesure qu'elles arrivent, avec délai borné de 15 s si le décodeur ne suit pas.
- La vérification du résultat du décodeur intervient avant validation de la piste.
- Numéros Python/UI/Gradle/script incrémentés à 0.855.

## Limites connues — ne pas utiliser comme APK de production
- Le FLAC source est encore copié intégralement depuis l’URI Android avant le décodage ; le gain concerne surtout la seconde attente.
- Une interruption USB n’arrête pas encore immédiatement le fil de décodage ; le nettoyage attend sa fin.
- Le compteur n’a pas été synchronisé avec le premier paquet USB ; une modification distincte reste nécessaire.
- Le comportement pendant underrun, arrêt/skip, DAC débranché n'a pas été testé sur matériel.
- Aucun APK n'a été compilé dans cet environnement (SDK/NDK/Gradle non disponibles).

## Contrôles réalisés ici
- g++ -std=c++17 -fsyntax-only sur flac_native.cpp et usb_iso_engine.cpp : OK.
- python -m py_compile sur le Python principal : OK.
- bash -n sur build-apk.sh : OK.

## Build sur Arch
Depuis la racine virt854/, avec ANDROID_SDK_ROOT, VIRTUOSO_NDK_DIR et VIRTUOSO_CMAKE_DIR configurés selon l’installation : ./build-apk.sh
Ne tester sur un DAC qu’après compilation réussie et sauvegarde de l’APK 0.854.
