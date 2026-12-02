#!/usr/bin/env bash
set -euo pipefail

# Pre-flight verification for Google Play Android App Bundles (.aab), signing
# key safety, merged release manifest metadata, and store graphic assets.
#
# Usage:
#   ./verify_release_aab.sh <flutter_project_dir> [--aab <path>] [--assets-dir <dir>] [--min-target-sdk 35]

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <flutter_project_dir> [--aab <path>] [--assets-dir <dir>] [--min-target-sdk 35]" >&2
  exit 2
fi

PROJECT_DIR="$(cd "$1" && pwd)"
shift

AAB_PATH="${PROJECT_DIR}/build/app/outputs/bundle/release/app-release.aab"
ASSETS_DIR=""
MIN_TARGET_SDK=35

while [[ $# -gt 0 ]]; do
  case "$1" in
    --aab) AAB_PATH="$2"; shift 2 ;;
    --assets-dir) ASSETS_DIR="$2"; shift 2 ;;
    --min-target-sdk) MIN_TARGET_SDK="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

echo "=== 1. Git Secret Hygiene Check ==="
if git -C "$PROJECT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  LEAKS=$(git -C "$PROJECT_DIR" status --short | grep -Ei "key\.properties|\.jks|\.keystore|service-account|play_store_assets" || true)
  if [[ -n "$LEAKS" ]]; then
    echo "FAIL: Sensitive release/Play assets visible in git status:" >&2
    echo "$LEAKS" >&2
    exit 1
  fi
  echo "OK: No keystore, key.properties, service-account JSON, or play_store_assets exposed in git status."
else
  echo "WARN: $PROJECT_DIR is not a git repository; skipped git secret check."
fi

echo "=== 2. Signed Release AAB Certificate Check ==="
if [[ ! -f "$AAB_PATH" ]]; then
  echo "FAIL: AAB not found at $AAB_PATH" >&2
  exit 1
fi
ls -lh "$AAB_PATH"

KEYTOOL="$(command -v keytool || true)"
if [[ -z "$KEYTOOL" && -x /home/linuxbrew/.linuxbrew/bin/keytool ]]; then
  KEYTOOL="/home/linuxbrew/.linuxbrew/bin/keytool"
fi
if [[ -z "$KEYTOOL" ]]; then
  echo "FAIL: keytool not found in PATH." >&2
  exit 1
fi

CERT_INFO="$(LC_ALL=C "$KEYTOOL" -printcert -jarfile "$AAB_PATH")"
if echo "$CERT_INFO" | grep -qi "Android Debug"; then
  echo "FAIL: AAB is signed with Android Debug key! Configure release signingConfigs first." >&2
  exit 1
fi
echo "$CERT_INFO" | grep -E "Owner:|Issuer:|SHA256:"

echo "=== 3. Merged Release Manifest Check ==="
MANIFEST="${PROJECT_DIR}/build/app/intermediates/merged_manifest/release/processReleaseMainManifest/AndroidManifest.xml"
if [[ -f "$MANIFEST" ]]; then
  python3 - "$MANIFEST" "$MIN_TARGET_SDK" <<'PY'
import sys
import xml.etree.ElementTree as ET

manifest_path, min_target_str = sys.argv[1], int(sys.argv[2])
NS = "{http://schemas.android.com/apk/res/android}"
root = ET.parse(manifest_path).getroot()
pkg = root.attrib.get("package", "unknown")
uses_sdk = root.find("uses-sdk")
min_sdk = int(uses_sdk.attrib.get(f"{NS}minSdkVersion", 0)) if uses_sdk is not None else 0
target_sdk = int(uses_sdk.attrib.get(f"{NS}targetSdkVersion", 0)) if uses_sdk is not None else 0
app = root.find("application")
cleartext = app.attrib.get(f"{NS}usesCleartextTraffic", "false") if app is not None else "unknown"
perms = [el.attrib.get(f"{NS}name", "") for el in root.findall("uses-permission")]

print(f"package={pkg} minSdk={min_sdk} targetSdk={target_sdk} usesCleartextTraffic={cleartext}")
print("permissions:", perms)
assert target_sdk >= min_target_str, f"targetSdkVersion {target_sdk} < required {min_target_str}"
PY
else
  echo "INFO: Merged release manifest not found at $MANIFEST; skipped manifest SDK check."
fi

if [[ -n "$ASSETS_DIR" ]]; then
  echo "=== 4. Play Store Graphic Assets Check ==="
  python3 - "$ASSETS_DIR" <<'PY'
import glob, os, sys
from PIL import Image

assets = sys.argv[1]
icon_p = os.path.join(assets, "app_icon_512x512.png")
feat_p = os.path.join(assets, "feature_graphic_1024x500.png")
shots = sorted(glob.glob(os.path.join(assets, "screenshots/*.png")))

for label, path, exp_size, max_b in [
    ("icon", icon_p, (512, 512), 1024 * 1024),
    ("featureGraphic", feat_p, (1024, 500), 15 * 1024 * 1024),
]:
    assert os.path.isfile(path), f"Missing {label}: {path}"
    sz = os.path.getsize(path)
    with Image.open(path) as im:
        assert im.size == exp_size, f"{label} expected {exp_size}, got {im.size}"
        assert sz <= max_b, f"{label} size {sz} > {max_b}"
        print(f"OK {label}: {im.size[0]}x{im.size[1]} ({sz} B)")

assert 2 <= len(shots) <= 8, f"Expected 2-8 screenshots, found {len(shots)}"
for sp in shots:
    with Image.open(sp) as im:
        w, h = im.size
        ratio = max(w, h) / max(1, min(w, h))
        assert min(w, h) >= 320 and max(w, h) <= 3840 and ratio <= 2.0, f"Invalid screenshot {sp}: {w}x{h}"
        print(f"OK screenshot {os.path.basename(sp)}: {w}x{h} ({os.path.getsize(sp)} B)")
PY
fi

echo "=== VERIFY_RELEASE_AAB PASSED ==="
