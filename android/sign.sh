#!/usr/bin/env bash
# Signs the release APK:
#   DEVFLOW_KEYSTORE_PASSWORD=... android/sign.sh KEYSTORE [UNSIGNED_APK] [SIGNED_APK]
#   DEVFLOW_KEYSTORE_PASSWORD_FILE=/path/to/file android/sign.sh KEYSTORE ...
# The key and its password stay outside the repository. A phone takes an update only when it
# is signed with the same key as the app it has, so losing the key means that every phone
# has to remove the app and pair again.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
keystore=${1:?"usage: sign.sh KEYSTORE [UNSIGNED_APK] [SIGNED_APK]"}
unsigned=${2:-$here/app/build/outputs/apk/release/app-release-unsigned.apk}
signed=${3:-$here/app/build/outputs/apk/release/DevFlow-Android.apk}

if [[ -n ${DEVFLOW_KEYSTORE_PASSWORD_FILE:-} ]]; then
  password="file:$DEVFLOW_KEYSTORE_PASSWORD_FILE"
elif [[ -n ${DEVFLOW_KEYSTORE_PASSWORD:-} ]]; then
  export DEVFLOW_KEYSTORE_PASSWORD
  password="env:DEVFLOW_KEYSTORE_PASSWORD"
else
  echo "Set DEVFLOW_KEYSTORE_PASSWORD or DEVFLOW_KEYSTORE_PASSWORD_FILE." >&2
  exit 1
fi

sdk=${ANDROID_HOME:?"Set ANDROID_HOME to the Android SDK."}
tools=$(ls -d "$sdk"/build-tools/*/ | sort -V | tail -1)

"$tools/zipalign" -c -P 16 4 "$unsigned"
"$tools/apksigner" sign --ks "$keystore" --ks-pass "$password" --out "$signed" "$unsigned"
rm -f "$signed.idsig"
"$tools/apksigner" verify --print-certs "$signed"
echo "$signed"
