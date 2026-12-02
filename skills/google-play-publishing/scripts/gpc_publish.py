#!/usr/bin/env python3
"""
Automate Google Play Console releases via Google Play Developer API v3 (androidpublisher).

Supports .aab upload, track release assignment, localized store listings, contact details,
graphics/screenshot replacement, validation-only runs, and offline --dry-run checks.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PLAY_SCOPE = "https://www.googleapis.com/auth/androidpublisher"
MAX_TITLE_LEN = 30
MAX_SHORT_DESC_LEN = 80
MAX_FULL_DESC_LEN = 4000
MAX_RELEASE_NOTES_LEN = 500
VALID_TRACKS = ("internal", "alpha", "beta", "production")
VALID_STATUSES = ("draft", "completed", "halted", "inProgress")


@dataclass(frozen=True)
class ImageSpec:
    image_type: str
    mime_type: str
    max_bytes: int
    exact_size: tuple[int, int] | None = None
    min_dim: int = 320
    max_dim: int = 3840
    max_aspect: float = 2.0


IMAGE_SPECS = {
    "icon": ImageSpec("icon", "image/png", 1024 * 1024, exact_size=(512, 512)),
    "featureGraphic": ImageSpec("featureGraphic", "image/png", 15 * 1024 * 1024, exact_size=(1024, 500)),
    "phoneScreenshots": ImageSpec("phoneScreenshots", "image/png", 8 * 1024 * 1024),
}


def _read_optional_text(direct: str | None, file_path: str | None, label: str, max_len: int) -> str | None:
    if direct and file_path:
        raise ValueError(f"Pass only one of direct value or file for {label}.")
    value = Path(file_path).read_text(encoding="utf-8").strip() if file_path else direct
    if value is not None and len(value) > max_len:
        raise ValueError(f"{label} exceeds Play Store limit: {len(value)} > {max_len} chars.")
    return value


def _validate_image(path: str, spec: ImageSpec) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Image not found ({spec.image_type}): {path}")
    size_bytes = p.stat().st_size
    if size_bytes <= 0 or size_bytes > spec.max_bytes:
        raise ValueError(f"{spec.image_type} size invalid ({size_bytes} B, max {spec.max_bytes} B): {path}")

    ext = p.suffix.lower()
    mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
    info: dict[str, Any] = {"path": str(p), "bytes": size_bytes, "mime": mime}

    try:
        from PIL import Image  # optional check; degrades gracefully if PIL is absent

        with Image.open(p) as im:
            w, h = im.size
        info["dimensions"] = f"{w}x{h}"
        if spec.exact_size and (w, h) != spec.exact_size:
            raise ValueError(f"{spec.image_type} must be {spec.exact_size[0]}x{spec.exact_size[1]}, got {w}x{h}: {path}")
        if not spec.exact_size:
            if min(w, h) < spec.min_dim or max(w, h) > spec.max_dim:
                raise ValueError(f"{spec.image_type} dimensions {w}x{h} outside [{spec.min_dim}, {spec.max_dim}]: {path}")
            ratio = max(w, h) / max(1, min(w, h))
            if ratio > spec.max_aspect:
                raise ValueError(f"{spec.image_type} aspect ratio {ratio:.2f} exceeds {spec.max_aspect}: {path}")
    except ImportError:
        info["dimensions"] = "unchecked (Pillow not installed)"
    return info


def _load_credentials_info(creds_arg: str | None) -> tuple[str, dict[str, Any] | str]:
    raw_env = os.environ.get("GOOGLE_PLAY_JSON_KEY", "").strip()
    source = creds_arg or raw_env
    if not source:
        raise ValueError(
            "Missing Play Service Account JSON. Pass --credentials <file.json> or set GOOGLE_PLAY_JSON_KEY."
        )
    if source.lstrip().startswith("{"):
        return ("info", json.loads(source))
    p = Path(source)
    if not p.is_file():
        raise FileNotFoundError(f"Credentials file not found: {source}")
    return ("file", str(p))


def _build_client(creds_arg: str | None):
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Missing Google API dependencies. Run: pip install google-api-python-client google-auth"
        ) from exc

    kind, payload = _load_credentials_info(creds_arg)
    if kind == "info":
        creds = service_account.Credentials.from_service_account_info(payload, scopes=[PLAY_SCOPE])
    else:
        creds = service_account.Credentials.from_service_account_file(payload, scopes=[PLAY_SCOPE])
    return build("androidpublisher", "v3", credentials=creds, cache_discovery=False)


def _upload_image_group(
    edits,
    package: str,
    edit_id: str,
    language: str,
    image_type: str,
    paths: list[str],
    replace_existing: bool,
    MediaFileUpload,
):
    if replace_existing:
        edits.images().deleteall(
            packageName=package,
            editId=edit_id,
            language=language,
            imageType=image_type,
        ).execute()
    for item in paths:
        mime = "image/jpeg" if Path(item).suffix.lower() in (".jpg", ".jpeg") else "image/png"
        media = MediaFileUpload(item, mimetype=mime, resumable=True)
        edits.images().upload(
            packageName=package,
            editId=edit_id,
            language=language,
            imageType=image_type,
            media_body=media,
        ).execute()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Publish or stage Android AAB, listings, graphics, and track releases via Play API v3."
    )
    parser.add_argument("--package", required=True, help="Android applicationId (e.g. com.example.myapp)")
    parser.add_argument("--credentials", help="Path to Service Account JSON (or set GOOGLE_PLAY_JSON_KEY)")
    parser.add_argument("--aab", help="Path to signed release .aab bundle")
    parser.add_argument("--track", default="internal", choices=VALID_TRACKS, help="Target track (default: internal)")
    parser.add_argument(
        "--status",
        default="draft",
        choices=VALID_STATUSES,
        help="Track release status (default: draft; use draft for brand-new draft apps)",
    )
    parser.add_argument("--user-fraction", type=float, help="Rollout fraction (0..1) when status is inProgress")
    parser.add_argument("--language", default="pt-BR", help="BCP-47 listing locale (default: pt-BR)")
    parser.add_argument("--release-notes", help="Release notes text (<= 500 chars)")
    parser.add_argument("--release-notes-file", help="Path to UTF-8 release notes file (<= 500 chars)")
    parser.add_argument("--title", help="Store app title (<= 30 chars)")
    parser.add_argument("--short-desc", help="Short description (<= 80 chars)")
    parser.add_argument("--full-desc", help="Full description (<= 4000 chars)")
    parser.add_argument("--full-desc-file", help="Path to UTF-8 full description file (<= 4000 chars)")
    parser.add_argument("--contact-email", help="App store contact email")
    parser.add_argument("--contact-website", help="App store contact website URL")
    parser.add_argument("--contact-phone", help="App store contact phone in +E.164 format")
    parser.add_argument("--icon", help="512x512 app icon PNG/JPG")
    parser.add_argument("--feature-graphic", help="1024x500 feature graphic PNG/JPG")
    parser.add_argument("--screenshots", nargs="+", help="2-8 phone screenshots (e.g. screenshots/*.png)")
    parser.add_argument("--replace-images", action="store_true", help="Clear target imageType before upload")
    parser.add_argument("--validate-only", action="store_true", help="Call edits.validate without committing")
    parser.add_argument(
        "--changes-not-sent-for-review",
        action="store_true",
        help="Commit edit without sending automatically to Play review",
    )
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs and print planned API steps locally")
    return parser.parse_args(argv)


def validate_inputs(args: argparse.Namespace) -> dict[str, Any]:
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z0-9_]+)+$", args.package):
        raise ValueError(f"Invalid Android package name: {args.package}")

    title = _read_optional_text(args.title, None, "title", MAX_TITLE_LEN)
    short_desc = _read_optional_text(args.short_desc, None, "shortDescription", MAX_SHORT_DESC_LEN)
    full_desc = _read_optional_text(args.full_desc, args.full_desc_file, "fullDescription", MAX_FULL_DESC_LEN)
    release_notes = _read_optional_text(
        args.release_notes, args.release_notes_file, "releaseNotes", MAX_RELEASE_NOTES_LEN
    )

    if any(x is not None for x in (title, short_desc, full_desc)) and not all(
        x is not None for x in (title, short_desc, full_desc)
    ):
        raise ValueError("Store listing update requires --title, --short-desc, and --full-desc/--full-desc-file together.")

    if args.contact_phone:
        normalized_phone = re.sub(r"[\s\-()]", "", args.contact_phone)
        if not re.match(r"^\+[1-9]\d{6,14}$", normalized_phone):
            raise ValueError(f"contact-phone must be E.164 (+<country><number>), got: {args.contact_phone}")

    if args.status == "inProgress" and not (args.user_fraction and 0.0 < args.user_fraction < 1.0):
        raise ValueError("--user-fraction in (0, 1) is required when --status inProgress.")

    plan: dict[str, Any] = {
        "package": args.package,
        "language": args.language,
        "track": args.track,
        "status": args.status,
        "validate_only": args.validate_only,
        "changes_not_sent_for_review": args.changes_not_sent_for_review,
        "actions": [],
    }

    if args.aab:
        aab_path = Path(args.aab)
        if not aab_path.is_file() or aab_path.stat().st_size == 0:
            raise FileNotFoundError(f"AAB bundle missing or empty: {args.aab}")
        plan["aab"] = {"path": str(aab_path), "bytes": aab_path.stat().st_size}
        plan["actions"].extend(["edits.bundles.upload", "edits.tracks.update"])

    if title is not None:
        plan["listing"] = {
            "language": args.language,
            "title_len": len(title),
            "short_len": len(short_desc or ""),
            "full_len": len(full_desc or ""),
        }
        plan["actions"].append("edits.listings.update")

    if any((args.contact_email, args.contact_website, args.contact_phone)):
        plan["details"] = {
            k: v
            for k, v in (
                ("contactEmail", args.contact_email),
                ("contactWebsite", args.contact_website),
                ("contactPhone", args.contact_phone),
            )
            if v
        }
        plan["actions"].append("edits.details.update")

    images: dict[str, list[dict[str, Any]]] = {}
    if args.icon:
        images["icon"] = [_validate_image(args.icon, IMAGE_SPECS["icon"])]
    if args.feature_graphic:
        images["featureGraphic"] = [_validate_image(args.feature_graphic, IMAGE_SPECS["featureGraphic"])]
    if args.screenshots:
        if len(args.screenshots) > 8:
            raise ValueError(f"Play Store supports at most 8 phoneScreenshots per locale (got {len(args.screenshots)}).")
        images["phoneScreenshots"] = [_validate_image(p, IMAGE_SPECS["phoneScreenshots"]) for p in args.screenshots]
    if images:
        plan["images"] = images
        if args.replace_images:
            plan["actions"].append("edits.images.deleteall")
        plan["actions"].append("edits.images.upload")

    if not plan["actions"]:
        raise ValueError("Nothing to do: pass at least one of --aab, listing copy, contact details, or images.")

    plan["parsed"] = {
        "title": title,
        "short_desc": short_desc,
        "full_desc": full_desc,
        "release_notes": release_notes,
    }
    return plan


def execute_edit(args: argparse.Namespace, plan: dict[str, Any]) -> None:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    service = _build_client(args.credentials)
    edits = service.edits()
    edit = edits.insert(packageName=args.package, body={}).execute()
    edit_id = edit["id"]
    print(f"Opened Play edit: {edit_id}")

    parsed = plan["parsed"]
    try:
        if args.aab:
            media = MediaFileUpload(args.aab, mimetype="application/octet-stream", resumable=True)
            bundle = edits.bundles().upload(packageName=args.package, editId=edit_id, media_body=media).execute()
            vcode = str(bundle["versionCode"])
            print(f"Uploaded AAB versionCode={vcode} sha256={bundle.get('sha256', '')[:16]}...")

            release_obj: dict[str, Any] = {"versionCodes": [vcode], "status": args.status}
            if args.status == "inProgress":
                release_obj["userFraction"] = args.user_fraction
            if parsed["release_notes"]:
                release_obj["releaseNotes"] = [{"language": args.language, "text": parsed["release_notes"]}]
            edits.tracks().update(
                packageName=args.package,
                editId=edit_id,
                track=args.track,
                body={"track": args.track, "releases": [release_obj]},
            ).execute()
            print(f"Updated track '{args.track}' with status='{args.status}'.")

        if parsed["title"] is not None:
            edits.listings().update(
                packageName=args.package,
                editId=edit_id,
                language=args.language,
                body={
                    "title": parsed["title"],
                    "shortDescription": parsed["short_desc"],
                    "fullDescription": parsed["full_desc"],
                },
            ).execute()
            print(f"Updated listing copy for {args.language}.")

        if "details" in plan:
            details_body = {"defaultLanguage": args.language, **plan["details"]}
            edits.details().update(packageName=args.package, editId=edit_id, body=details_body).execute()
            print("Updated app contact details.")

        if args.icon:
            _upload_image_group(
                edits, args.package, edit_id, args.language, "icon", [args.icon], args.replace_images, MediaFileUpload
            )
        if args.feature_graphic:
            _upload_image_group(
                edits,
                args.package,
                edit_id,
                args.language,
                "featureGraphic",
                [args.feature_graphic],
                args.replace_images,
                MediaFileUpload,
            )
        if args.screenshots:
            _upload_image_group(
                edits,
                args.package,
                edit_id,
                args.language,
                "phoneScreenshots",
                args.screenshots,
                args.replace_images,
                MediaFileUpload,
            )

        edits.validate(packageName=args.package, editId=edit_id).execute()
        print("Play API edits.validate PASSED.")

        if args.validate_only:
            edits.delete(packageName=args.package, editId=edit_id).execute()
            print("Validate-only run complete; deleted staging edit.")
            return

        commit_kwargs: dict[str, Any] = {
            "packageName": args.package,
            "editId": edit_id,
        }
        if args.changes_not_sent_for_review:
            commit_kwargs["changesNotSentForReview"] = True
        committed = edits.commit(**commit_kwargs).execute()
        print(f"Committed Play edit {committed.get('id')} successfully.")
    except HttpError as err:
        msg = err.content.decode("utf-8", errors="replace") if hasattr(err, "content") else str(err)
        if "changesNotSentForReview" in msg and not args.changes_not_sent_for_review:
            print("HINT: Re-run with --changes-not-sent-for-review to stage this edit without auto-submitting.", file=sys.stderr)
        if "draft app" in msg.lower() and args.status != "draft":
            print("HINT: Brand-new unreleased apps require --status draft on initial API uploads.", file=sys.stderr)
        raise


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        plan = validate_inputs(args)
        if args.dry_run:
            printable = {k: v for k, v in plan.items() if k != "parsed"}
            print("=== GPC DRY-RUN VALIDATION PASSED ===")
            print(json.dumps(printable, indent=2, ensure_ascii=False))
            return 0
        execute_edit(args, plan)
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
