# Google Play Store Compliance, Assets & Audit Checklists

Ground-truth checklist distilled from real Flutter/Android releases on Google Play Console.

---

## 1. Codebase-to-Play-Console Compliance Mapping

Always inspect merged release artifacts and backend endpoints **before** answering Play Console declarations:

| Code Signal to Inspect | Play Console Form | Accurate Answer Rule |
| :--- | :--- | :--- |
| `defaultConfig.applicationId` in `android/app/build.gradle.kts` | Package name | Must match the registered app ID exactly (e.g. `com.example.myapp`). |
| `signingConfigs.release` + `keytool -printcert -jarfile app-release.aab` | Play App Signing | Release bundle must NOT be signed by `CN=Android Debug`. |
| Merged manifest `targetSdkVersion` | API level policy | Must satisfy Google Play's active target API minimum (`>= 35` for 2025/2026+ submissions). |
| No login screen / demo user (`demoUserId`) | Detalhes do login (*App access*) | Select "All functionality available without special access". If an account wall exists, supply valid test credentials. |
| No AdMob / `com.google.android.gms.permission.AD_ID` | Anúncios / Advertising ID | Answer **No** to ads and **No** to Advertising ID. |
| `android.permission.CAMERA` (e.g., `mobile_scanner`) | Permissões / Segurança dos dados | Document on-device barcode scanning only; confirm camera frames are never recorded or uploaded (must match runtime behavior). |
| API base URL (`http://...` vs `https://...`) & `usesCleartextTraffic` | Segurança dos dados (*Encryption in transit*) | Only claim "All data encrypted in transit = **Yes**" once release builds talk exclusively over `https://` TLS and cleartext traffic to backend is removed. While pointing at `http://<ip>`, truthfully answer **No**. |
| Searches, user reviews, wardrobe / SOTD APIs | Segurança dos dados (*Data types*) | Declare collected optional types accurately (`User IDs`, `In-app search history`, `Other user-generated content` -> Purpose: *App functionality*, Shared: *No*). |
| App monetization & legal account type | Status do comerciante (*DSA*) | If Play Console shows the developer account registered as Trader (*comerciante*), ask the user to confirm whether that status applies to this specific app before saving. |

---

## 2. Graphic & Metadata Specifications

- **Store Title (`title`)**: `<= 30` characters (`MyApp`).
- **Short Description (`shortDescription`)**: `<= 80` characters. Verify length programmatically with Python `len(s)`.
- **Full Description (`fullDescription`)**: `<= 4000` characters. Avoid keyword stuffing, competitor trademark spam, or unverified claims ("#1 best app").
- **App Icon (`icon`)**: PNG/JPEG, exact `512×512` px, `<= 1 MB`. Keep background clean and centered within adaptive safe zone.
- **Feature Graphic (`featureGraphic`)**: PNG/JPEG, exact `1024×500` px, `<= 15 MB`. Use high-contrast left-aligned typography and dark radial vignette blending without hard rectangular cutouts around product renders.
- **Phone Screenshots (`phoneScreenshots`)**:
  - Format: PNG or JPEG, min edge `>= 320 px`, max edge `<= 3840 px`, aspect ratio `<= 2:1` (clean target: `1080×1920`, `9:16` portrait).
  - Recommended count: `4` to `8` screenshots showing real app flows.
  - Crop away Android top status bar (clock/battery/icons), bottom 3-button OS bar, and any OEM floating tabs (e.g., Samsung Edge panel handle strip on the right border).
  - Never include Flutter `RIGHT OVERFLOWED BY ...` debug banners or stale/broken imagery.

---

## 3. Privacy Policy Requirements

- Must be a publicly reachable non-editable HTML page returning **HTTP `200`** on standard `GET` requests (HTTPS strongly recommended).
- FastAPI `@app.get("/privacy", response_class=HTMLResponse)` works cleanly, though note FastAPI `@app.get` only handles `GET` (`HEAD` returns `405`, while browsers/Play crawlers use `GET`; supporting `@app.api_route("/privacy", methods=["GET", "HEAD"])` avoids any `HEAD`-based link checkers failing!).
- Keep an identical static fallback copy (`play_store_assets/privacy_policy.html`) ready for HTTPS hosting (GitHub Pages / Cloudflare Pages / Caddy domain).
- Before deploying, verify live content contains the app name, package ID, camera usage disclosure, and real developer support email (never `[YOUR_CONTACT_EMAIL]`).

---

## 4. Field-Tested Troubleshooting Guide

- **Play Console rejects developer phone number**: Must strictly follow **E.164** with `+` at the very start (e.g. `+1 555 010 0199`, never `1+ 555 ...`).
- **`keytool -printcert` fails under Portuguese locale (`pt_BR`)**: Java `keytool` can throw `MissingFormatArgumentException: Format specifier '%2$s'` under `pt_BR` localization. Prefix commands with **`LC_ALL=C keytool -printcert -jarfile <aab>`**.
- **Built-in browser upload blocked (`setInputFiles` / `fileChooser`) on `play.google.com`**: Sandboxed browser agents may be blocked by security policy from uploading local files on `play.google.com` (`NAVIGATION_NEEDS_PERMISSION`). Switch to [gpc_publish.py](../scripts/gpc_publish.py) (`androidpublisher v3` Service Account API) or hand back cleanly for user upload in the open browser tab.
- **Personal Account Production Lock (12 Testers / 14 Days)**: Google Play accounts registered as Personal Developer require publishing a **Closed Testing** (*Teste fechado*) release first and keeping at least **12 opted-in testers** active continuously for **14 days** before unlocking the **Apply for Production** button.
