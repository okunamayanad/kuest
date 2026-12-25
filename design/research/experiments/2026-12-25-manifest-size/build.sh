#!/bin/bash
# Run from the repository root with JAVA_HOME set to JDK 21.
set -eu
src=$(dirname "$0")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -r probe/quest-probe/{gradle,gradlew,gradle.properties,local.properties,settings.gradle,build.gradle} "$tmp/"
mkdir -p "$tmp/app/src/main/java"
sed s/dev.kuest.probe/dev.kuest.minsizetest/g probe/quest-probe/app/build.gradle > "$tmp/app/build.gradle"
cp "$src/Panel.java" "$tmp/app/src/main/java/"
cp "$src/AndroidManifest.xml" "$tmp/app/src/main/"
(cd "$tmp" && bash gradlew --offline -q assembleDebug)
adb install -r "$tmp/app/build/outputs/apk/debug/app-debug.apk"
