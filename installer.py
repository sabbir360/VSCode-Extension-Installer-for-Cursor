#!/usr/bin/env python3
import argparse
from datetime import datetime
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

MARKETPLACE_API = (
    "https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery"
)
ASSET_VSIX = "Microsoft.VisualStudio.Services.VSIXPackage"
FAILED_LOG = Path("failed.log")
WARNING_LOG = Path("warning.log")
INFO_LOG = Path("info.log")


def cursor_extensions_dir() -> Path:
    system = platform.system()

    if system == "Darwin":
        return Path.home() / ".cursor" / "extensions"
    if system == "Windows":
        return Path(os.environ["USERPROFILE"]) / ".cursor" / "extensions"

    return Path.home() / ".cursor" / "extensions"


def parse_extension_id(value: str) -> str:
    value = value.strip()

    # Marketplace URL:
    # https://marketplace.visualstudio.com/items?itemName=ms-python.python
    m = re.search(r"itemName=([^&]+)", value)
    if m:
        return m.group(1)

    return value


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _format_message(message: str) -> str:
    text = message.strip() or "-"
    lines = text.splitlines()
    return "\n".join(f"  {line}" for line in lines)


def write_log(path: Path, extension_id: str, status: str, message: str):
    with path.open("a", encoding="utf-8") as fp:
        fp.write(f"[{now_iso()}]\n")
        fp.write(f"Extension: {extension_id}\n")
        fp.write(f"Status: {status}\n")
        fp.write("Message:\n")
        fp.write(f"{_format_message(message)}\n")
        fp.write("-" * 72 + "\n")


def log_failed(extension_id: str, message: str):
    write_log(FAILED_LOG, extension_id, "FAILED", message)


def log_warning(extension_id: str, message: str):
    write_log(WARNING_LOG, extension_id, "WARNING", message)


def log_info(extension_id: str, message: str):
    write_log(INFO_LOG, extension_id, "SUCCESS", message)


def init_logs():
    stamp = f"\n{'=' * 28} RUN STARTED {now_iso()} {'=' * 28}\n"
    for path in (FAILED_LOG, WARNING_LOG, INFO_LOG):
        with path.open("w", encoding="utf-8") as fp:
            fp.write(stamp)


def marketplace_query(extension_id: str) -> dict:
    body = {
        "filters": [
            {
                "criteria": [
                    {
                        "filterType": 7,
                        "value": extension_id,
                    }
                ],
                "pageNumber": 1,
                "pageSize": 1,
                "sortBy": 0,
                "sortOrder": 0,
            }
        ],
        "assetTypes": [ASSET_VSIX],
        "flags": 914,
    }

    req = urllib.request.Request(
        MARKETPLACE_API,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json;api-version=7.2-preview.1;excludeUrls=true",
            "User-Agent": "cursor-vscode-marketplace-sync",
        },
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=30) as res:
        return json.loads(res.read().decode("utf-8"))


def latest_marketplace_info(extension_id: str):
    data = marketplace_query(extension_id)

    extensions = data.get("results", [{}])[0].get("extensions", [])
    if not extensions:
        raise RuntimeError(
            f"Extension not found on VS Code Marketplace: {extension_id}"
        )

    ext = extensions[0]
    latest = ext["versions"][0]

    version = latest["version"]
    vsix_url = None

    for file in latest.get("files", []):
        if file.get("assetType") == ASSET_VSIX:
            vsix_url = file.get("source")
            break

    if not vsix_url:
        raise RuntimeError(f"No VSIX download URL found for: {extension_id}")

    return version, vsix_url


def installed_version(extension_id: str, ext_dir: Path):
    publisher, name = extension_id.lower().split(".", 1)

    if not ext_dir.exists():
        return None

    candidates = []

    for child in ext_dir.iterdir():
        if not child.is_dir():
            continue

        package_json = child / "package.json"
        if not package_json.exists():
            continue

        try:
            data = json.loads(package_json.read_text(encoding="utf-8"))
        except Exception:
            continue

        installed_id = (
            f"{data.get('publisher', '').lower()}.{data.get('name', '').lower()}"
        )
        if installed_id == f"{publisher}.{name}":
            candidates.append(data.get("version"))

    return sorted(candidates)[-1] if candidates else None


def list_installed_extensions(ext_dir: Path):
    if not ext_dir.exists():
        return {}

    installed = {}

    for child in ext_dir.iterdir():
        if not child.is_dir():
            continue

        package_json = child / "package.json"
        if not package_json.exists():
            continue

        try:
            data = json.loads(package_json.read_text(encoding="utf-8"))
        except Exception:
            continue

        publisher = data.get("publisher", "").strip().lower()
        name = data.get("name", "").strip().lower()
        version = data.get("version")

        if not publisher or not name or not version:
            continue

        extension_id = f"{publisher}.{name}"
        previous = installed.get(extension_id)

        if previous is None or str(version) > str(previous):
            installed[extension_id] = str(version)

    return installed


def download_vsix(url: str, extension_id: str) -> Path:
    tmp = Path(tempfile.mkdtemp())
    path = tmp / f"{extension_id}.vsix"

    print(f"Downloading {extension_id}...")
    urllib.request.urlretrieve(url, path)

    return path


def install_vsix(vsix_path: Path):
    cursor_cli = shutil.which("cursor")

    if not cursor_cli:
        raise RuntimeError(
            "Cursor CLI not found. In Cursor, run: "
            "Command Palette -> Shell Command: Install 'cursor' command in PATH"
        )

    subprocess.run(
        [cursor_cli, "--install-extension", str(vsix_path), "--force"],
        check=True,
    )


def sync_extension(extension_id: str):
    extension_id = parse_extension_id(extension_id)

    if "." not in extension_id:
        raise ValueError("Use full extension id, e.g. ms-python.python")

    ext_dir = cursor_extensions_dir()
    current = installed_version(extension_id, ext_dir)
    latest, vsix_url = latest_marketplace_info(extension_id)

    print(f"\nExtension: {extension_id}")
    print(f"Cursor installed: {current or 'not installed'}")
    print(f"Marketplace latest: {latest}")

    if current == latest:
        print("Already up to date.")
        log_info(extension_id, f"Already up to date at version {latest}")
        return

    vsix = download_vsix(vsix_url, extension_id)

    try:
        install_vsix(vsix)
        action = "Updated" if current else "Installed"
        print(f"{action} {extension_id} to {latest}")
        log_info(extension_id, f"{action} to {latest}")
    finally:
        shutil.rmtree(vsix.parent, ignore_errors=True)


def sync_installed_extensions_from_marketplace():
    ext_dir = cursor_extensions_dir()
    installed = list_installed_extensions(ext_dir)

    if not installed:
        print(f"No installed Cursor extensions found in: {ext_dir}")
        log_warning("scan", f"No installed Cursor extensions found in: {ext_dir}")
        return

    print(
        f"Checking {len(installed)} installed Cursor extension(s) against "
        "VS Code Marketplace..."
    )

    updated = 0
    already_latest = 0
    skipped_not_found = 0
    failed = 0

    for extension_id in sorted(installed):
        current = installed[extension_id]

        print(f"\nExtension: {extension_id}")
        print(f"Cursor installed: {current}")

        try:
            latest, vsix_url = latest_marketplace_info(extension_id)
        except RuntimeError as err:
            msg = str(err)
            if "Extension not found on VS Code Marketplace" in msg:
                print("Marketplace latest: not found (skipped)")
                log_warning(extension_id, "Not found on VS Code Marketplace (skipped)")
                skipped_not_found += 1
                continue

            print(f"Failed: {extension_id}: {err}", file=sys.stderr)
            log_failed(extension_id, str(err))
            failed += 1
            continue
        except Exception as err:
            print(f"Failed: {extension_id}: {err}", file=sys.stderr)
            log_failed(extension_id, str(err))
            failed += 1
            continue

        print(f"Marketplace latest: {latest}")

        if current == latest:
            print("Already up to date.")
            log_info(extension_id, f"Already up to date at version {latest}")
            already_latest += 1
            continue

        try:
            vsix = download_vsix(vsix_url, extension_id)
            try:
                install_vsix(vsix)
                print(f"Updated {extension_id} to {latest}")
                log_info(extension_id, f"Updated to {latest}")
                updated += 1
            finally:
                shutil.rmtree(vsix.parent, ignore_errors=True)
        except Exception as err:
            print(f"Failed: {extension_id}: {err}", file=sys.stderr)
            log_failed(extension_id, str(err))
            failed += 1

    print("\nDone.")
    print(f"Updated: {updated}")
    print(f"Already up to date: {already_latest}")
    print(f"Skipped (not on Marketplace): {skipped_not_found}")
    print(f"Failed: {failed}")


def main():
    parser = argparse.ArgumentParser(
        description="Install or update VS Code Marketplace extensions in Cursor."
    )
    parser.add_argument(
        "--update-installed",
        action="store_true",
        help=(
            "Scan installed Cursor extensions and update those found on "
            "VS Code Marketplace"
        ),
    )
    parser.add_argument(
        "extensions",
        nargs="*",
        help="Extension IDs or Marketplace URLs, e.g. ms-python.python",
    )

    args = parser.parse_args()
    init_logs()

    if not args.extensions and not args.update_installed:
        parser.error(
            "provide extension IDs/URLs or use --update-installed"
        )

    if args.update_installed:
        sync_installed_extensions_from_marketplace()

    for ext in args.extensions:
        try:
            sync_extension(ext)
        except Exception as e:
            print(f"Failed: {ext}: {e}", file=sys.stderr)
            parsed = parse_extension_id(ext)
            log_failed(parsed, str(e))


if __name__ == "__main__":
    main()
