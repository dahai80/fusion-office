#!/bin/bash
# Sign the unsigned HAP produced by hvigorw with local debug material.
# This hvigor's SignHap task only accepts DevEco-encrypted password
# ciphertext, so signing runs outside hvigor via hap-sign-tool.
# Material lives in ~/.ohos/config/fusion-office/ (password below must
# match the keystore password used when that material was created).
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
MAT="$HOME/.ohos/config/fusion-office"
JAVA="/Applications/DevEco-Studio.app/Contents/jbr/Contents/Home/bin/java"
[ -x "$JAVA" ] || JAVA="$(command -v java)"
TOOLCHAIN="/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/toolchains"
SIGN_TOOL="$TOOLCHAIN/lib/hap-sign-tool.jar"
KEYPWD='FusionOfficeDebug2027!KeyStore#9876'

UNSIGNED="$DIR/entry/build/default/outputs/default/entry-default-unsigned.hap"
SIGNED="$DIR/entry/build/default/outputs/default/entry-default-signed.hap"

if [ ! -f "$UNSIGNED" ]; then
    echo "[sign_hap] unsigned HAP not found: $UNSIGNED" >&2
    echo "[sign_hap] run: hvigorw assembleHap --mode module -p product=default --no-daemon" >&2
    exit 1
fi

echo "[sign_hap] signing $(basename "$UNSIGNED")"
"$JAVA" -jar "$SIGN_TOOL" sign-app \
    -mode localSign \
    -keyAlias debugKey \
    -keyPwd "$KEYPWD" \
    -keystoreFile "$MAT/officeKey.p12" \
    -keystorePwd "$KEYPWD" \
    -appCertFile "$MAT/officeApp.cer" \
    -profileFile "$MAT/officeProfile.p7b" \
    -profileSigned 1 \
    -inFile "$UNSIGNED" \
    -signAlg SHA256withECDSA \
    -compatibleVersion 12 \
    -outFile "$SIGNED"

echo "[sign_hap] verifying signature"
"$JAVA" -jar "$SIGN_TOOL" verify-app -inFile "$SIGNED" \
    -outCertChain "$DIR/entry/build/default/outputs/default/verify-chain.cer" \
    -outProfile "$DIR/entry/build/default/outputs/default/verify-profile.p7b"
echo "[sign_hap] done: $SIGNED"
