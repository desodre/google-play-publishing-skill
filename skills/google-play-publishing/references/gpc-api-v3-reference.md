# Google Play Developer API v3 (`androidpublisher`) Reference

Reference guide for automating Google Play Store releases, `.aab` uploads, store listings, graphics, and track promotion via the `androidpublisher v3` REST API (`https://androidpublisher.googleapis.com/androidpublisher/v3`).

---

## 1. Service Account Setup (Current Play Console Workflow)

Google removed the legacy "API Access -> Link Project" screen inside Play Console. Use standard IAM + **Users and permissions**:

1. **Google Cloud Console** (`https://console.cloud.google.com/`):
   - Select or create a Google Cloud Project.
   - Search **API Library** -> enable **Google Play Android Developer API** (`androidpublisher.googleapis.com`).
   - Go to **IAM & Admin → Service Accounts → + Create Service Account** (no GCP IAM role needed here).
   - Copy the generated email (`<name>@<project>.iam.gserviceaccount.com`).
   - Under **Keys → Add Key → Create new key → JSON**, download the credential JSON and store it **outside git** (or in CI secrets such as `GCP_SA_KEY_JSON`).
2. **Google Play Console** (`https://play.google.com/console`):
   - Open **Users and permissions** (*Usuários e permissões*) → **Invite new users**.
   - Paste the Service Account email.
   - Under **App permissions** (or **Account permissions**), select the target app(s) and grant only required release/store scopes:
     - *View app information and download service data*
     - *Release to testing tracks* / *Release to production, exclude devices, and use Play App Signing*
     - *Manage store presence* (for listings & images)
   - Save / Invite user.

Python dependencies (only needed for live API calls; `--dry-run` works with stdlib only):
```bash
pip install google-api-python-client google-auth
```
Required OAuth2 scope: `https://www.googleapis.com/auth/androidpublisher`.

---

## 2. The `edits` Transaction Lifecycle

Every bundle, track, text listing, or image mutation must happen inside an open `AppEdit` container and takes effect **only when committed**:

1. **Create Edit (`edits.insert`)**
   - `POST /applications/{packageName}/edits` -> returns `editId` (expires cleanly if uncommitted).
2. **Upload `.aab` (`edits.bundles.upload`)**
   - Uploads `application/octet-stream` media to `POST /upload/androidpublisher/v3/applications/{packageName}/edits/{editId}/bundles`.
   - Returns `{ "versionCode": <int>, "sha256": "..." }`.
   - Each upload requires a strictly increasing `versionCode` (cannot re-upload the same `versionCode`).
   - Note: `google-play-app-signing` must already be active for `.aab` uploads (new Play Console apps enroll automatically on first Play Console release or key upload).
3. **Assign Release to Track (`edits.tracks.update`)**
   - `PUT /applications/{packageName}/edits/{editId}/tracks/{track}`
   - Track values: `internal`, `alpha` (Closed Testing), `beta` (Open Testing), `production` (or custom closed track IDs).
   - Payload:
     ```json
     {
       "track": "internal",
       "releases": [
         {
           "versionCodes": ["1"],
           "status": "draft",
           "releaseNotes": [
             { "language": "pt-BR", "text": "Lançamento inicial..." }
           ]
         }
       ]
     }
     ```
   - `status` values: `"draft"`, `"completed"`, `"halted"`, `"inProgress"` (paired with `"userFraction": 0.1` for staged rollouts).
4. **Update Store Listings (`edits.listings.update` & `edits.details.update`)**
   - Localized store copy (`PUT /applications/{packageName}/edits/{editId}/listings/{language}`):
     - `title` (`<= 30` chars)
     - `shortDescription` (`<= 80` chars)
     - `fullDescription` (`<= 4000` chars)
   - App-wide contact details (`PUT /applications/{packageName}/edits/{editId}/details`):
     - `defaultLanguage`, `contactEmail`, `contactWebsite`, `contactPhone` (phone in `+E.164` format).
5. **Upload Store Images (`edits.images.deleteall` + `edits.images.upload`)**
   - `DELETE /applications/{packageName}/edits/{editId}/listings/{language}/{imageType}` clears existing images before uploading fresh sets so screenshots do not accumulate past the 8-image limit.
   - `POST /upload/.../listings/{language}/{imageType}` (`image/png` or `image/jpeg`).
   - Valid `imageType` values:
     - `icon` (exact `512×512`, `<= 1 MB`, max 1)
     - `featureGraphic` (exact `1024×500`, `<= 15 MB`, max 1)
     - `phoneScreenshots` (2–8 recommended, min 320 px, max 3840 px, aspect ratio <= 2:1)
     - `sevenInchScreenshots`, `tenInchScreenshots`, `tvBanner`, `tvScreenshots`, `wearScreenshots`
6. **Validate & Commit (`edits.validate` & `edits.commit`)**
   - `POST /applications/{packageName}/edits/{editId}:validate` checks constraints without applying changes.
   - `POST /applications/{packageName}/edits/{editId}:commit` (`?changesNotSentForReview=true|false`) applies the staged edit.

---

## 3. Critical API Gotchas

- **Brand-New "Draft App" Restriction**: Until an app has had at least one live published release, Google Play classifies it as a *draft app*. Attempting `status: "completed"` via `edits.tracks.update` on a draft app often fails with `PreconditionFailed: Only releases with status draft may be created on draft app` — use `--status draft` until initial review passes.
- **`changesNotSentForReview=true`**: When Play Console holds rejected changes, blocked policy states, or manual review queues, `edits.commit` returns HTTP `400`:
  *"Changes cannot be sent for review automatically. Please set the query parameter changesNotSentForReview to true."*
  Commit with `--changes-not-sent-for-review` to stage the `.aab`, copy, and images safely so the user submits manually from Play Console's **Publishing overview**.
- **First App Setup Cannot Be 100% API-Only**: The **very first** empty app record (`MyApp`, package `com.example.myapp`) and the 12 policy/compliance questionnaires below are UI-only in Google Play Console:
  - Creating a brand-new app entry in Play Console
  - **App Content** forms: Privacy Policy URL, App Access, Ads, IARC Content Rating, Target Audience, **Data Safety**, Government/Finance/Health, and **DSA Trader Status**
  - Adding tester email lists and triggering final initial production access applications (personal accounts require 12 testers / 14 days in Closed Testing).

---

## 4. Capability Matrix (API vs Play Console Web UI)

| Action | `androidpublisher v3` API | Play Console Web UI |
| :--- | :--- | :--- |
| Create new app record | No | Yes |
| Upload `.aab` bundles | Yes (`edits.bundles.upload`) | Yes |
| Update `title`, `shortDescription`, `fullDescription` | Yes (`edits.listings.update`) | Yes |
| Update `contactEmail`, `contactPhone`, `contactWebsite` | Yes (`edits.details.update`) | Yes |
| Replace `icon`, `featureGraphic`, `phoneScreenshots` | Yes (`edits.images.*`) | Yes |
| Assign release to track + release notes | Yes (`edits.tracks.update`) | Yes |
| Policy / Data Safety / IARC / Trader Status forms | No | Yes |
| Configure tester emails / Apply for Production | Partial (lists are easier in UI) | Yes |
