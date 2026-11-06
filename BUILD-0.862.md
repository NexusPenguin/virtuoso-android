# Virtuoso Android 0.862 — construction

Depuis la racine du projet : `./build-apk.sh`

Le script utilise le SDK Android déjà installé (`ANDROID_SDK_ROOT`, `ANDROID_HOME` ou `/opt/android-sdk`) et installe NDK 27.0.12077973 et CMake 3.22.1 **dans `toolchain/` du projet** à l'aide de `sdkmanager` si nécessaire. Il génère `local.properties` avec ces chemins au moment de construire. Ni `~/.mpf3/` ni un chemin utilisateur spécifique ne sont nécessaires.

Les Android SDK Command-line Tools (`sdkmanager`), Java et Gradle ou son wrapper restent nécessaires. En cas de téléchargement initial, la connexion Internet et l'acceptation des licences Android peuvent être nécessaires. Le fichier `toolchain/` est régénérable et n'est pas inclus dans l'archive.

APK produit : `MP3FD_Beta5.10_APK_0.862.apk`.
