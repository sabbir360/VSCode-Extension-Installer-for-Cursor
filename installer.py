#!/usr/bin/env python3
"""
Install or update VS Code Marketplace extensions in Cursor or Kiro.
Works on macOS, Linux, and Windows.
"""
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
import urllib.error
import urllib.request
from pathlib import Path

MARKETPLACE_API = (
    "https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery"
)
ASSET_VSIX = "Microsoft.VisualStudio.Services.VSIXPackage"
FAILED_LOG = Path("failed.log")
WARNING_LOG = Path("warning.log")
INFO_LOG = Path("info.log")

SUPPORTED_EDITORS = ("cursor", "kiro")

# Mapping of editor names to possible CLI binary names per platform.
# On Windows, editors may ship as .cmd/.exe wrappers with varying names.
_CLI_NAMES = {
    "cursor": ["cursor"],
    "kiro": ["kiro"],
}

IS_WINDOWS = platform.system() == "Windows"


def _home_dir() -> Path:
    """Return the user home directory in an OS-independent way."""
    if IS_WINDOWS:
        return Path(os.environ.get("USERPROFILE", str(Path.home())))
    return Path.home()


def extensions_dir(editor: str) -> Path:
    """Return the extensions directory for the chosen editor."""
    editor = editor.lower()
    if editor == "cursor":
        return _home_dir() / ".cursor" / "extensions"
    if editor == "kiro":
        return _home_dir() / ".kiro" / "extensions"
    raise ValueError(f"Unsupported editor: {editor}. Use one of: {SUPPORTED_EDITORS}")


def find_cli(editor: str) -> str:
    """Locate the CLI binary for the chosen editor.

    Tries each known binary name for the editor. On Windows, shutil.which()
    automatically appends PATHEXT suffixes (.cmd, .exe, .bat, etc.).
    """
    candidates = _CLI_NAMES.get(editor, [editor])
    for name in candidates:
        found = shutil.which(name)
        if found:
            return found

    raise RuntimeError(
        f"{editor.capitalize()} CLI not found. "
        f"In {editor.capitalize()}, run: "
        f"Command Palette -> Shell Command: Install '{editor}' command in PATH"
    )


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
            "User-Agent": "vscode-marketplace-extension-sync",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raise RuntimeError(
            f"Marketplace API returned HTTP {err.code} for {extension_id}"
        ) from err
    except urllib.error.URLError as err:
        raise RuntimeError(
            f"Network error querying Marketplace for {extension_id}: {err.reason}"
        ) from err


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
    try:
        urllib.request.urlretrieve(url, path)
    except (urllib.error.URLError, OSError) as err:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"Download failed for {extension_id}: {err}") from err

    return path


def install_vsix(vsix_path: Path, editor: str):
    cli = find_cli(editor)

    # Use shell=True on Windows when the CLI is a .cmd wrapper
    use_shell = IS_WINDOWS and cli.lower().endswith((".cmd", ".bat"))

    cmd = [cli, "--install-extension", str(vsix_path), "--force"]
    subprocess.run(
        cmd,
        check=True,
        shell=use_shell,
    )


def sync_extension(extension_id: str, editor: str):
    extension_id = parse_extension_id(extension_id)

    if "." not in extension_id:
        raise ValueError("Use full extension id, e.g. ms-python.python")

    ext_dir = extensions_dir(editor)
    current = installed_version(extension_id, ext_dir)
    latest, vsix_url = latest_marketplace_info(extension_id)

    editor_label = editor.capitalize()

    print(f"\nExtension: {extension_id}")
    print(f"{editor_label} installed: {current or 'not installed'}")
    print(f"Marketplace latest: {latest}")

    if current == latest:
        print("Already up to date.")
        log_info(extension_id, f"Already up to date at version {latest}")
        return

    vsix = download_vsix(vsix_url, extension_id)

    try:
        install_vsix(vsix, editor)
        action = "Updated" if current else "Installed"
        print(f"{action} {extension_id} to {latest}")
        log_info(extension_id, f"{action} to {latest}")
    finally:
        shutil.rmtree(vsix.parent, ignore_errors=True)


def sync_installed_extensions_from_marketplace(editor: str):
    ext_dir = extensions_dir(editor)
    installed = list_installed_extensions(ext_dir)
    editor_label = editor.capitalize()

    if not installed:
        print(f"No installed {editor_label} extensions found in: {ext_dir}")
        log_warning("scan", f"No installed {editor_label} extensions found in: {ext_dir}")
        return

    print(
        f"Checking {len(installed)} installed {editor_label} extension(s) against "
        "VS Code Marketplace..."
    )

    updated = 0
    already_latest = 0
    skipped_not_found = 0
    failed = 0

    for extension_id in sorted(installed):
        current = installed[extension_id]

        print(f"\nExtension: {extension_id}")
        print(f"{editor_label} installed: {current}")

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
                install_vsix(vsix, editor)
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
        description=(
            "Install or update VS Code Marketplace extensions in Cursor or Kiro."
        )
    )
    parser.add_argument(
        "--editor",
        choices=SUPPORTED_EDITORS,
        default="cursor",
        help="Target editor: cursor or kiro (default: cursor)",
    )
    parser.add_argument(
        "--update-installed",
        action="store_true",
        help=(
            "Scan installed extensions and update those found on "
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

    editor = args.editor.lower()

    if not args.extensions and not args.update_installed:
        parser.error(
            "provide extension IDs/URLs or use --update-installed"
        )

    if args.update_installed:
        sync_installed_extensions_from_marketplace(editor)

    for ext in args.extensions:
        try:
            sync_extension(ext, editor)
        except Exception as e:
            print(f"Failed: {ext}: {e}", file=sys.stderr)
            parsed = parse_extension_id(ext)
            log_failed(parsed, str(e))


if __name__ == "__main__":
    main()
