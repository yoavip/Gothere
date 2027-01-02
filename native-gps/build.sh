#!/usr/bin/env bash
set -euxo pipefail
cd "$(dirname "$0")"
SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:?Android SDK required}}"
BT="$SDK/build-tools/35.0.0"
JAR="$SDK/platforms/android-35/android.jar"
mkdir -p build/test build/classes build/dex
javac --release 8 -d build/test app/src/org/gothere/yallalive/gps/Check.java tests/CheckTest.java
java -cp build/test org.gothere.yallalive.gps.CheckTest
javac --release 8 -cp "$JAR" -d build/classes $(find app/src -name '*.java')
"$BT/d8" --lib "$JAR" --min-api 30 --output build/dex $(find build/classes -name '*.class')
"$BT/aapt2" link -I "$JAR" --manifest app/AndroidManifest.xml --min-sdk-version 30 --target-sdk-version 35 --version-code 1 --version-name 0.1.0 -o build/unsigned.apk
(cd build/dex && zip -j ../unsigned.apk classes.dex)
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk
keytool -genkeypair -keystore build/pilot.key -storepass android -keypass android -alias pilot -keyalg RSA -keysize 2048 -validity 365 -dname 'CN=Yalla GPS pilot' -noprompt
"$BT/apksigner" sign --ks build/pilot.key --ks-pass pass:android --key-pass pass:android --out build/yalla-gps-pilot.apk build/aligned.apk
"$BT/apksigner" verify --verbose build/yalla-gps-pilot.apk
