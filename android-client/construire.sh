#!/usr/bin/env bash
# Compile sans Gradle, avec les outils Android installés et Java 17+.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
: "${ANDROID_HOME:?Renseignez le dossier racine du SDK Android.}"
: "${SOLUTION_PLUS_ANDROID_KEYSTORE:?Renseignez le chemin du fichier PKCS12 privé.}"
: "${SOLUTION_PLUS_ANDROID_STORE_PASS:?Renseignez le mot de passe de la clé dans l’environnement.}"
export SOLUTION_PLUS_ANDROID_STORE_PASS
BT="${SOLUTION_PLUS_ANDROID_BUILD_TOOLS:-$ANDROID_HOME/build-tools/36.0.0}"
SDK="${SOLUTION_PLUS_ANDROID_PLATFORM:-$ANDROID_HOME/platforms/android-36/android.jar}"
JAVA="${JAVA_HOME:+$JAVA_HOME/bin/}java"
JAVAC="${JAVA_HOME:+$JAVA_HOME/bin/}javac"
export PATH="${JAVA_HOME:+$JAVA_HOME/bin:}$PATH"
out="${1:-$here/dist}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
build="$(mktemp -d)"
trap 'rm -rf "$build"' EXIT
mkdir -p "$build/classes" "$build/dex"
"$BT/aapt2" compile --dir "$here/res" -o "$build/resources.zip"
"$BT/aapt2" link -I "$SDK" --manifest "$here/AndroidManifest.xml" "$build/resources.zip" -o "$build/app-unpacked.apk"
"$JAVAC" -encoding UTF-8 --release 11 -classpath "$SDK" -d "$build/classes" "$here/src/fr/solutionplus/client/MainActivity.java"
"$BT/d8" --min-api 26 --lib "$SDK" --output "$build/dex" "$build/classes/fr/solutionplus/client/MainActivity.class"
(cd "$build/dex" && zip -q -0 "$build/app-unpacked.apk" classes.dex)
"$BT/zipalign" -P 16 -f 4 "$build/app-unpacked.apk" "$build/app-aligned.apk"
"$BT/apksigner" sign --ks "$SOLUTION_PLUS_ANDROID_KEYSTORE" --ks-key-alias solution-plus \
  --ks-pass env:SOLUTION_PLUS_ANDROID_STORE_PASS --v4-signing-enabled false \
  --out "$out/Solution-Plus-V2-Android.apk" "$build/app-aligned.apk"
"$BT/apksigner" verify --verbose --print-certs "$out/Solution-Plus-V2-Android.apk"
"$BT/aapt2" dump badging "$out/Solution-Plus-V2-Android.apk" | sed -n '1,17p'

