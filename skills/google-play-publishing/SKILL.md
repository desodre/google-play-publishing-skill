---
name: google-play-publishing
description: >-
  Guides end-to-end Android and Flutter app publishing to Google Play Console using a hybrid
  workflow: Google Play Developer API v3 (androidpublisher) for automated AAB, listing, graphic,
  and track uploads paired with Play Console web UI declarations. Use when signing release
  builds, building .aab bundles, preparing Play Store graphics/screenshots, authoring Privacy Policy
  or Data Safety / IARC forms, automating Play uploads, or troubleshooting GPC API / Play Console
  validation errors.
license: MIT
metadata:
  author: desodre
  version: "1.0.0"
---

# Google Play Publishing (`androidpublisher v3` + Play Console UI)

Use a **hybrid strategy** when publishing Android or Flutter apps to Google Play:

- **Google Play Developer API v3 (`androidpublisher`) via [gpc_publish.py](./scripts/gpc_publish.py)** for repeatable uploads of `.aab` bundles, store listing copy, icons, feature graphics, phone screenshots, and track releases. This avoids browser sandbox `setInputFiles` restrictions on `play.google.com`.
- **Play Console Web UI** (after manual user sign-in on `accounts.google.com`) for initial app creation, Policy / App Content declarations (Privacy Policy, App Access, Ads, IARC Content Rating, Target Audience, Data Safety, Government/Finance/Health, DSA Trader Status), Closed Testing tester lists, and final user-confirmed submission.

```
[1. Release Keystore + .aab] --> [2. Pre-Flight Verify] --> [3. Graphics & /privacy]
                                                                       |
   [6. Final User Review] <-- [5. GPC API v3 Edits] <-- [4. Play Console UI Forms]
```

## Steps

### 1. Harden Release Signing & Build `.aab`
1. Protect signing credentials and export staging folders in `.gitignore` **before** creating any key files:
   `android/key.properties`, `android/app/*.jks`, `android/app/*.keystore`, `*-service-account*.json`, `play_store_assets/`.
2. Generate a `2048`-bit RSA upload keystore (`upload-keystore.jks`, mode `600`) and `android/key.properties` if absent; configure `signingConfigs.create("release")` in Kotlin DSL `android/app/build.gradle.kts` loading `rootProject.file("key.properties")`. Never echo or commit keystore passwords.
3. Build the Android App Bundle:
   ```bash
   flutter build appbundle --release
   ```

### 2. Run Pre-Flight Bundle & Asset Verification
Run [verify_release_aab.sh](./scripts/verify_release_aab.sh) before uploading anything:
```bash
./scripts/verify_release_aab.sh \
  /path/to/flutter_project \
  --aab /path/to/app-release.aab \
  --assets-dir /path/to/play_store_assets \
  --min-target-sdk 35
```
Confirm:
- Sensitive files (`key.properties`, `*.jks`, service account JSONs) do **not** appear in `git status`.
- Certificate owner (`LC_ALL=C keytool -printcert -jarfile ...`) is your release identity, **not** `CN=Android Debug`.
- Merged release manifest declares `targetSdkVersion >= 35`, expected `applicationId`, and only intentional permissions (`CAMERA`, `INTERNET`, no unexpected `AD_ID`).

### 3. Prepare Store Graphics & Clean Screenshots
Follow exact Play Store constraints in [play-store-compliance.md](./references/play-store-compliance.md):
- **App icon**: `512×512` PNG (`<= 1 MB`, opaque or clean branding fill).
- **Feature graphic**: `1024×500` PNG (`<= 15 MB`).
- **Phone screenshots**: `>= 2` clean `1080×1920` (`9:16`) PNGs capturing live UI screens with Android status bar, bottom system navigation bar, debug banners, and OEM side-panel handles (e.g., Samsung Edge handle) cropped cleanly away. Inspect every generated PNG visually before uploading.

### 4. Verify Privacy Policy & Compliance Audit
Consult [play-store-compliance.md](./references/play-store-compliance.md) to match code reality 1:1:
1. Ensure the Privacy Policy URL (`/privacy` or static HTTPS page) returns **HTTP 200** with a real support email (zero placeholder tokens).
2. Disclose runtime permissions honestly (e.g., on-device barcode scanning only for `CAMERA`) and answer **Data Safety** encryption in transit truthfully (`No` while API endpoints use `http://`, `Yes` only after TLS/HTTPS is enforced).
3. Account for Google Play personal developer rules (e.g., E.164 phone format `+<country><area><number>` never `<country>+`, and `>= 12` opted-in testers for `>= 14` continuous days in Closed Testing before Production unlock).

### 5. Automate Bundle, Listings, Images & Tracks via GPC API v3
See [gpc-api-v3-reference.md](./references/gpc-api-v3-reference.md) for Service Account setup (**Google Cloud IAM** + Play Console **Users and permissions**, no legacy "API Access" menu) and `androidpublisher` v3 Edits lifecycle (`insert` -> `bundles.upload` / `listings.update` / `details.update` / `images.deleteall`+`upload` / `tracks.update` -> `validate` -> `commit`).

Always dry-run and validate before committing:
```bash
# 1. Local dry-run validation (checks character limits, image sizes, and API payload)
python3 ./scripts/gpc_publish.py \
  --package com.example.myapp \
  --aab play_store_assets/app-release.aab \
  --track internal --status draft \
  --language en-US \
  --title "My App" \
  --short-desc "Short summary under 80 characters." \
  --full-desc-file store_desc.txt \
  --icon play_store_assets/app_icon_512x512.png \
  --feature-graphic play_store_assets/feature_graphic_1024x500.png \
  --screenshots play_store_assets/screenshots/*.png \
  --replace-images \
  --contact-email you@example.com \
  --dry-run

# 2. Validate against Play API without committing, then commit draft
python3 ./scripts/gpc_publish.py ... --credentials path/to/sa.json --validate-only
python3 ./scripts/gpc_publish.py ... --credentials path/to/sa.json --changes-not-sent-for-review
```

### 6. Play Console Web UI Rules & Safety Guardrails
- **Auth boundaries**: Never try to automate or bypass `accounts.google.com` or CAPTCHAs. If login is required in a browser session, pause cleanly and ask the user to sign in directly in the browser pane.
- **No guessed legal choices**: Inspect and confirm account-level legal questions such as **DSA Trader Status** (*Status do comerciante*) or contact details with the user before saving.
- **Draft-first default**: Keep `status: draft` and stop before clicking final irreversible "Send for review / Start rollout" buttons unless the user explicitly instructs live submission.
