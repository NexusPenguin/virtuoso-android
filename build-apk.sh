#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$project_dir"

sdk_dir="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-/opt/android-sdk}}"
if [[ ! -d "$sdk_dir" ]]; then
    echo "SDK Android introuvable : $sdk_dir" >&2
    exit 1
fi

ndk_version="27.0.12077973"
cmake_version="3.22.1"
tools_root="$project_dir/toolchain"
ndk_home="$tools_root/ndk/$ndk_version"
cmake_home="$tools_root/cmake/$cmake_version"

# Installer NDK et CMake dans le PROJET, jamais dans ~/.mpf3 ou le SDK global.
if [[ ! -f "$ndk_home/source.properties" || ! -x "$cmake_home/bin/cmake" ]]; then
    sdkmanager=""
    for candidate in \
        "$sdk_dir/cmdline-tools/latest/bin/sdkmanager" \
        "$sdk_dir/tools/bin/sdkmanager" \
        /opt/android-sdk/cmdline-tools/latest/bin/sdkmanager; do
        if [[ -x "$candidate" ]]; then sdkmanager="$candidate"; break; fi
    done
    if [[ -z "$sdkmanager" ]] && command -v sdkmanager >/dev/null 2>&1; then
        sdkmanager="$(command -v sdkmanager)"
    fi
    if [[ -z "$sdkmanager" ]]; then
        echo "sdkmanager introuvable. Installer Android SDK Command-line Tools dans $sdk_dir." >&2
        exit 1
    fi
    mkdir -p "$tools_root"
    packages=()
    [[ -f "$ndk_home/source.properties" ]] || packages+=("ndk;$ndk_version")
    [[ -x "$cmake_home/bin/cmake" ]] || packages+=("cmake;$cmake_version")
    echo "Installation locale des outils Android dans $tools_root"
    "$sdkmanager" --sdk_root="$tools_root" "${packages[@]}"
fi

[[ -f "$ndk_home/source.properties" ]] || { echo "NDK non installé : $ndk_home" >&2; exit 1; }
[[ -x "$cmake_home/bin/cmake" ]] || { echo "CMake non installé : $cmake_home" >&2; exit 1; }
printf 'sdk.dir=%s\nndk.dir=%s\ncmake.dir=%s\n' "$sdk_dir" "$ndk_home" "$cmake_home" > "$project_dir/local.properties"

if [[ -d /usr/lib/jvm/java-17-openjdk ]]; then
    export JAVA_HOME=/usr/lib/jvm/java-17-openjdk
    export PATH="$JAVA_HOME/bin:$PATH"
fi

# Construire le wrapper Gradle compatible AGP, si absent.
if [[ ! -x ./gradlew || ! -f gradle/wrapper/gradle-wrapper.jar ]]; then
    command -v gradle >/dev/null 2>&1 || { echo "Gradle et wrapper indisponibles." >&2; exit 1; }
    tmp_wrapper_dir="$(mktemp -d)"
    trap 'rm -rf "$tmp_wrapper_dir"' EXIT
    printf "rootProject.name = 'virtuoso-wrapper'\n" > "$tmp_wrapper_dir/settings.gradle"
    (cd "$tmp_wrapper_dir" && gradle wrapper --gradle-version 8.13 --distribution-type bin)
    cp "$tmp_wrapper_dir/gradlew" "$project_dir/gradlew"
    cp -r "$tmp_wrapper_dir/gradle" "$project_dir/gradle"
    chmod +x "$project_dir/gradlew"
fi

python3 "$project_dir/tools/sync_version.py" --check
android_version="$(sed -n 's/^androidVersion=//p' "$project_dir/version.properties")"
product_series="$(sed -n 's/^productSeries=//p' "$project_dir/version.properties")"
apk_name="MP3FD_Beta${product_series}_APK_${android_version}.apk"
rm -f "$project_dir/$apk_name"
./gradlew --no-daemon clean assembleDebug
apk="$project_dir/app/build/outputs/apk/debug/$apk_name"
if [[ ! -f "$apk" ]]; then
    echo "APK attendu introuvable : $apk" >&2
    find "$project_dir/app/build/outputs/apk/debug" -maxdepth 1 -type f -printf '  %f\n' >&2 || true
    exit 1
fi
# Copier l’APK final vers le dossier de livraison demandé.
output_dir="/home/fredbottaro/Documents/Penguin-in-the-Cloud/---INFORMATIQUE---/FredPlayer"
mkdir -p "$output_dir"
cp -f "$apk" "$output_dir/$apk_name"
echo "APK Virtuoso Android ${android_version} : $output_dir/$apk_name"
