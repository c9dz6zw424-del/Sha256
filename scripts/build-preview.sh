#!/usr/bin/env bash
set -euo pipefail

sdk="${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK location}"
compiler="${ECJ_JAR:?Set ECJ_JAR to the Eclipse compiler JAR}"
tools="$sdk/build-tools/35.0.0"
platform="$sdk/platforms/android-35/android.jar"
output="${1:-app/build/outputs/apk/debug/app-debug.apk}"
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT

project=app/src/main
mkdir -p "$scratch/classes" "$scratch/dex" "$(dirname "$output")"
sed '1s/<manifest /<manifest package="com.studio3622.android" /' "$project/AndroidManifest.xml" > "$scratch/AndroidManifest.xml"
"$tools/aapt2" compile --dir "$project/res" -o "$scratch/resources.zip"
"$tools/aapt2" link -I "$platform" --manifest "$scratch/AndroidManifest.xml" \
    --min-sdk-version 26 --target-sdk-version 35 --version-code 1 --version-name 1.0.0 \
    -A "$project/assets" -o "$scratch/unsigned.apk" "$scratch/resources.zip"
java -jar "$compiler" -8 -encoding UTF-8 -bootclasspath "$platform:$tools/core-lambda-stubs.jar" \
    -d "$scratch/classes" "$project/java/com/studio3622/android/StudioActivity.java"
(cd "$scratch/classes" && zip -qr "$scratch/classes.jar" .)
"$tools/d8" --min-api 26 --lib "$platform" --output "$scratch/dex" "$scratch/classes.jar"
zip -q -j "$scratch/unsigned.apk" "$scratch/dex/classes.dex"
"$tools/zipalign" -f 4 "$scratch/unsigned.apk" "$scratch/aligned.apk"

keystore="${STUDIO_DEBUG_KEYSTORE:-$scratch/debug.keystore}"
if [ ! -f "$keystore" ]; then
    keytool -genkeypair -keystore "$keystore" -storepass android -keypass android \
        -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
        -dname 'CN=Android Debug,O=Android,C=US'
fi
"$tools/apksigner" sign --ks "$keystore" --ks-pass pass:android --ks-key-alias androiddebugkey \
    --out "$output" "$scratch/aligned.apk"
"$tools/apksigner" verify --verbose "$output"
"$tools/aapt2" dump badging "$output" | sed -n '/^package:/p; /^application-label:/p'
