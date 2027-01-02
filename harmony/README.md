---
doc_id: fusion-office/harmony-readme
product: fusion-office
class: app
entry: guided-ui
doc_type: readme
title: { zh: "HarmonyOS HAP 外壳（issue #165）", en: "HarmonyOS HAP shell (issue #165)" }
audience: developer
status: stable
version: 1.0.0
updated: 2027-01-01
owner: "@dahai"
source_of_truth:
  - harmony/README.md
---

# HarmonyOS (HAP) shell

Native HAP wrapper that runs the five static app builds (documents,
spreadsheet, presentation, pdf, pm) on HarmonyOS. Phase 3 of issue #165.

## Architecture

- `entry/src/main/ets/loopback/LoopbackServer.ets` — minimal HTTP/1.1 server
  bound to `127.0.0.1` only. Scans for a free port in `18480-18489`, serves
  the five app dists from `entry/src/main/resources/rawfile/apps/<app>/`
  with gzip-aware static file responses and correct MIME types
  (wasm, woff2, dic/aff dictionaries included).
- `entry/src/main/ets/catalog/AppCatalog.ets` — home grid definition for the
  five apps.
- `entry/src/main/ets/pages/Home.ets` — native home page listing the apps.
- `entry/src/main/ets/pages/AppView.ets` — single ArkWeb `Web` component per
  app loading `http://127.0.0.1:<port>/<app>/index.html`.
- `entry/src/main/resources/rawfile/apps/` — staged app dists, produced by
  `scripts/build-hap.mjs` (`npm run harmony:build` from the repo root). Not
  committed; rebuild before building the HAP.

The Web content never touches the network: everything is served from the
on-device loopback server.

## Build and sign

Requires DevEco Studio (SDK 5.0.0 / API 12) on macOS.

```bash
# 1. stage the five app dists into harmony/entry/.../rawfile/apps/
npm run harmony:build

# 2. build the unsigned HAP (hvigor cannot sign, see below)
cd harmony
DEVECO_SDK_HOME=/Applications/DevEco-Studio.app/Contents/sdk \
  /Applications/DevEco-Studio.app/Contents/tools/hvigor/bin/hvigorw \
  assembleHap --mode module -p product=default --no-daemon

# 3. sign outside hvigor
./sign_hap.sh
# -> entry/build/default/outputs/default/entry-default-signed.hap
```

### Why signing runs outside hvigor

This hvigor version routes every `signingConfigs` password through
`DecipherUtil.decryptPwd`, which only accepts DevEco-encrypted even-length
hex ciphertext; plaintext passwords fail with error `00303116` / `00303117`.
`build-profile.json5` therefore ships with `signingConfigs` commented out
(assembleHap emits an unsigned HAP with a `WARN: No signingConfig`), and
`sign_hap.sh` signs with `hap-sign-tool.jar` from the OpenHarmony toolchain
(`sign-app` + `verify-app`).

Signing material lives outside the repo in `~/.ohos/config/fusion-office/`:
`officeKey.p12` (alias `debugKey`), `officeApp.cer` (3-cert chain), and
`officeProfile.p7b` (profile for bundle `com.fusion.office.harmonyos`,
debug type). `sign_hap.sh` holds the keystore password; regenerate the
material with standard `openssl`/`hap-sign-tool` commands if it rotates.

## Install and verify on device

```bash
hdc -t <target> install entry/build/default/outputs/default/entry-default-signed.hap
hdc shell aa start -b com.fusion.office.harmonyos -a EntryAbility
hilog | grep FusionOffice   # expect "listening on 127.0.0.1:18480"
```

Verified 2027-01-01 on emulator `127.0.0.1:5555`: all five apps load with
HTTP 200 from the loopback server (fonts, wasm, dictionaries included) and
the app recovers after force-stop + relaunch.

## Bundle identity

- bundleName `com.fusion.office.harmonyos` (AppScope/app.json5)
- versionCode `1000000`, versionName `1.0.0`
