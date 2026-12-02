# Google Play Publishing — Agent Skill (`androidpublisher v3`)

An open [Agent Skills](https://agentskills.io) package that equips AI coding agents (Antigravity, Claude Code, Cursor, Codex, Copilot) to publish Android and Flutter apps to **Google Play Console** reliably using a hybrid workflow:

- **Google Play Developer API v3 (`androidpublisher`)** via a zero-dependency-dry-run Python CLI (`gpc_publish.py`) for repeatable `.aab`, store listing, icon, feature graphic, screenshot, and track uploads.
- **Pre-flight Release Auditor** (`verify_release_aab.sh`) that checks `.gitignore` secret hygiene, verifies production signing certificates (`LC_ALL=C keytool`, rejecting `Android Debug`), checks compiled `targetSdkVersion >= 35` & merged permissions, and validates Play Store image dimensions.
- **Up-to-date Play Console Playbooks** covering current Service Account setup (Google Cloud IAM + Play Console **Users and permissions**), Draft App `status: "draft"` rules, `changesNotSentForReview=true`, Data Safety HTTP vs HTTPS honesty, IARC / DSA Trader Status declarations, E.164 phone validation, and Personal Account 12-tester / 14-day Closed Testing requirements.

## Installation

Install directly into any agent workspace via the [skills.sh](https://skills.sh) CLI:

```bash
npx skills add desodre/google-play-publishing-skill
```

Or list available skills in this repository:

```bash
npx skills add desodre/google-play-publishing-skill --list
```

Manual installation (Antigravity / `.agents/skills/`):

```bash
git clone https://github.com/desodre/google-play-publishing-skill.git
cp -r google-play-publishing-skill/skills/google-play-publishing .agents/skills/
```

## Included Contents

```text
skills/google-play-publishing/
├── SKILL.md                              # Main agent runbook (progressive disclosure)
├── references/
│   ├── gpc-api-v3-reference.md           # androidpublisher v3 setup, Edits lifecycle & gotchas
│   └── play-store-compliance.md          # Data Safety, Privacy Policy, graphics specs & troubleshooting
└── scripts/
    ├── gpc_publish.py                    # Python CLI for androidpublisher v3 (--dry-run, --validate-only, commit)
    └── verify_release_aab.sh             # Pre-flight verifier for keystore safety, AAB cert, SDK & graphics
```

## Quick Usage Examples

### 1. Pre-flight verification of a release `.aab` and Play Store graphics
```bash
./skills/google-play-publishing/scripts/verify_release_aab.sh \
  /path/to/your_flutter_app \
  --aab /path/to/app-release.aab \
  --assets-dir /path/to/play_store_assets \
  --min-target-sdk 35
```

### 2. Local `--dry-run` before touching Google Play API
```bash
python3 ./skills/google-play-publishing/scripts/gpc_publish.py \
  --package com.example.myapp \
  --aab build/app/outputs/bundle/release/app-release.aab \
  --track internal \
  --status draft \
  --language en-US \
  --title "My App" \
  --short-desc "Short description under 80 characters." \
  --full-desc "Full store description under 4000 characters." \
  --icon play_store_assets/app_icon_512x512.png \
  --feature-graphic play_store_assets/feature_graphic_1024x500.png \
  --screenshots play_store_assets/screenshots/*.png \
  --replace-images \
  --dry-run
```

### 3. Validate & commit to Google Play Developer API v3
```bash
pip install google-api-python-client google-auth

# Validate without committing
python3 ./skills/google-play-publishing/scripts/gpc_publish.py ... --credentials sa.json --validate-only

# Stage changes safely without auto-submitting to review
python3 ./skills/google-play-publishing/scripts/gpc_publish.py ... --credentials sa.json --changes-not-sent-for-review
```

## License

MIT — see [LICENSE](./LICENSE).
