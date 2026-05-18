#!/usr/bin/env python3
"""
Interactive VS Code Marketplace extension installer for Cursor and Kiro.
Uses keyboard-driven menus. Works on macOS, Linux, and Windows.
"""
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
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Platform detection
# ---------------------------------------------------------------------------
IS_WINDOWS = platform.system() == "Windows"

# ---------------------------------------------------------------------------
# Keyboard input (cross-platform)
# ---------------------------------------------------------------------------
if IS_WINDOWS:
    import msvcrt

    def _read_key():
        """Read a single keypress on Windows. Returns special keys as tuples."""
        ch = msvcrt.getch()
        if ch in (b"\x00", b"\xe0"):
            # Arrow keys and special keys have a two-byte sequence
            ch2 = msvcrt.getch()
            if ch2 == b"H":
                return "up"
            elif ch2 == b"P":
                return "down"
            elif ch2 == b"K":
                return "left"
            elif ch2 == b"M":
                return "right"
            return "unknown"
        if ch == b"\r":
            return "enter"
        if ch == b"\x1b":
            return "esc"
        if ch == b"\x03":
            raise KeyboardInterrupt
        return ch.decode("utf-8", errors="replace")

else:
    import termios
    import tty

    def _read_key():
        """Read a single keypress on Unix. Returns special keys as strings."""
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
            if ch == "\x1b":
                seq = sys.stdin.read(1)
                if seq == "[":
                    code = sys.stdin.read(1)
                    if code == "A":
                        return "up"
                    elif code == "B":
                        return "down"
                    elif code == "C":
                        return "right"
                    elif code == "D":
                        return "left"
                return "esc"
            if ch in ("\r", "\n"):
                return "enter"
            if ch == "\x03":
                raise KeyboardInterrupt
            return ch
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)


# ---------------------------------------------------------------------------
# Terminal helpers
# ---------------------------------------------------------------------------
def clear_screen():
    os.system("cls" if IS_WINDOWS else "clear")


def get_terminal_width():
    try:
        return os.get_terminal_size().columns
    except OSError:
        return 80


# ---------------------------------------------------------------------------
# Interactive menu components
# ---------------------------------------------------------------------------
CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"


def print_header(title):
    width = get_terminal_width()
    print(f"\n{BOLD}{CYAN}{'─' * width}{RESET}")
    print(f"{BOLD}{CYAN}  {title}{RESET}")
    print(f"{BOLD}{CYAN}{'─' * width}{RESET}\n")


def select_menu(title, options, descriptions=None):
    """Display an interactive menu. Returns the index of the selected option.

    Navigate with ↑/↓ arrow keys, confirm with Enter, quit with Esc/q.
    """
    selected = 0

    while True:
        clear_screen()
        print_header(title)

        for i, option in enumerate(options):
            if i == selected:
                prefix = f"  {GREEN}▸ {BOLD}{option}{RESET}"
            else:
                prefix = f"    {DIM}{option}{RESET}"

            if descriptions and i < len(descriptions):
                print(f"{prefix}  {DIM}— {descriptions[i]}{RESET}")
            else:
                print(prefix)

        print(f"\n  {DIM}↑/↓ Navigate  │  Enter Select  │  q/Esc Back{RESET}")

        key = _read_key()

        if key == "up":
            selected = (selected - 1) % len(options)
        elif key == "down":
            selected = (selected + 1) % len(options)
        elif key == "enter":
            return selected
        elif key in ("q", "esc"):
            return None


def multi_select_menu(title, options, descriptions=None):
    """Display a multi-select menu. Returns list of selected indices.

    Navigate with ↑/↓, toggle with Space, confirm with Enter, quit with Esc/q.
    """
    cursor = 0
    selected = set()

    while True:
        clear_screen()
        print_header(title)

        for i, option in enumerate(options):
            check = f"{GREEN}✓{RESET}" if i in selected else " "
            if i == cursor:
                line = f"  {GREEN}▸{RESET} [{check}] {BOLD}{option}{RESET}"
            else:
                line = f"    [{check}] {DIM}{option}{RESET}"

            if descriptions and i < len(descriptions):
                print(f"{line}  {DIM}— {descriptions[i]}{RESET}")
            else:
                print(line)

        print(f"\n  {DIM}↑/↓ Navigate  │  Space Toggle  │  Enter Confirm  │  a All  │  q/Esc Back{RESET}")

        key = _read_key()

        if key == "up":
            cursor = (cursor - 1) % len(options)
        elif key == "down":
            cursor = (cursor + 1) % len(options)
        elif key == " ":
            if cursor in selected:
                selected.discard(cursor)
            else:
                selected.add(cursor)
        elif key == "a":
            if len(selected) == len(options):
                selected.clear()
            else:
                selected = set(range(len(options)))
        elif key == "enter":
            return sorted(selected)
        elif key in ("q", "esc"):
            return None


def input_prompt(prompt_text):
    """Simple text input with a styled prompt. Returns None if user wants to go back."""
    print(f"\n  {CYAN}▸{RESET} {prompt_text}")
    print(f"    {DIM}(separate multiple with spaces, or paste Marketplace URLs){RESET}")
    print(f"    {DIM}(leave empty and press Enter to go back){RESET}")
    try:
        value = input(f"    {GREEN}>{RESET} ")
        return value.strip() or None
    except (EOFError, KeyboardInterrupt):
        return None


def confirm_prompt(message):
    """Yes/No confirmation using arrow keys."""
    options = ["Yes", "No"]
    result = select_menu(message, options)
    return result == 0


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
MARKETPLACE_API = (
    "https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery"
)
ASSET_VSIX = "Microsoft.VisualStudio.Services.VSIXPackage"
FAILED_LOG = Path("failed.log")
WARNING_LOG = Path("warning.log")
INFO_LOG = Path("info.log")

SUPPORTED_EDITORS = ("cursor", "kiro")

_CLI_NAMES = {
    "cursor": ["cursor"],
    "kiro": ["kiro"],
}


# ---------------------------------------------------------------------------
# Core logic (unchanged from previous version)
# ---------------------------------------------------------------------------
def _home_dir() -> Path:
    if IS_WINDOWS:
        return Path(os.environ.get("USERPROFILE", str(Path.home())))
    return Path.home()


def extensions_dir(editor: str) -> Path:
    editor = editor.lower()
    if editor == "cursor":
        return _home_dir() / ".cursor" / "extensions"
    if editor == "kiro":
        return _home_dir() / ".kiro" / "extensions"
    raise ValueError(f"Unsupported editor: {editor}")


def find_cli(editor: str) -> str:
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
                "criteria": [{"filterType": 7, "value": extension_id}],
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
    print(f"  Downloading {extension_id}...")
    try:
        urllib.request.urlretrieve(url, path)
    except (urllib.error.URLError, OSError) as err:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"Download failed for {extension_id}: {err}") from err
    return path


def install_vsix(vsix_path: Path, editor: str):
    cli = find_cli(editor)
    use_shell = IS_WINDOWS and cli.lower().endswith((".cmd", ".bat"))
    cmd = [cli, "--install-extension", str(vsix_path), "--force"]
    subprocess.run(cmd, check=True, shell=use_shell)


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
def action_install_extensions(editor: str):
    """Prompt user for extension IDs and install/update them."""
    clear_screen()
    print_header(f"Install Extensions → {editor.capitalize()}")

    raw = input_prompt("Enter extension ID(s) or Marketplace URL(s):")
    if not raw:
        return

    ext_ids = raw.split()
    parsed = []
    for ext in ext_ids:
        eid = parse_extension_id(ext)
        if "." not in eid:
            print(f"  {RED}✗ Skipping '{eid}' — use full ID (publisher.name){RESET}")
            continue
        parsed.append(eid)

    if not parsed:
        print(f"\n  {YELLOW}No valid extension IDs. Returning to menu.{RESET}")
        _pause()
        return

    # Confirm before proceeding
    print(f"\n  Extensions to process:")
    for eid in parsed:
        print(f"    • {eid}")

    proceed = confirm_prompt(f"Install/update {len(parsed)} extension(s) in {editor.capitalize()}?")
    if not proceed:
        return

    clear_screen()
    print_header(f"Installing Extensions → {editor.capitalize()}")

    init_logs()
    ext_dir = extensions_dir(editor)

    for eid in parsed:
        _sync_one(eid, editor, ext_dir)

    _pause()


def action_update_all(editor: str):
    """Scan installed extensions and update outdated ones."""
    clear_screen()
    print_header(f"Update All Installed Extensions → {editor.capitalize()}")

    ext_dir = extensions_dir(editor)
    installed = list_installed_extensions(ext_dir)

    if not installed:
        print(f"  {YELLOW}No extensions found in: {ext_dir}{RESET}")
        _pause()
        return

    print(f"  Found {BOLD}{len(installed)}{RESET} installed extension(s).\n")

    # Confirm before proceeding
    proceed = confirm_prompt(
        f"Check and update all {len(installed)} extension(s) in {editor.capitalize()}?"
    )
    if not proceed:
        return

    clear_screen()
    print_header(f"Updating All Extensions → {editor.capitalize()}")

    init_logs()

    print(f"  Checking {len(installed)} extension(s) against Marketplace...\n")

    updated = 0
    already_latest = 0
    skipped = 0
    failed = 0

    for eid in sorted(installed):
        current = installed[eid]
        sys.stdout.write(f"  {eid} (v{current}) ... ")
        sys.stdout.flush()

        try:
            latest, vsix_url = latest_marketplace_info(eid)
        except RuntimeError as err:
            if "Extension not found" in str(err):
                print(f"{DIM}not on Marketplace (skipped){RESET}")
                log_warning(eid, "Not found on Marketplace")
                skipped += 1
            else:
                print(f"{RED}error: {err}{RESET}")
                log_failed(eid, str(err))
                failed += 1
            continue
        except Exception as err:
            print(f"{RED}error: {err}{RESET}")
            log_failed(eid, str(err))
            failed += 1
            continue

        if current == latest:
            print(f"{GREEN}up to date{RESET}")
            log_info(eid, f"Already up to date at {latest}")
            already_latest += 1
            continue

        print(f"{YELLOW}v{current} → v{latest}{RESET}")
        try:
            vsix = download_vsix(vsix_url, eid)
            try:
                install_vsix(vsix, editor)
                print(f"    {GREEN}✓ Updated to {latest}{RESET}")
                log_info(eid, f"Updated to {latest}")
                updated += 1
            finally:
                shutil.rmtree(vsix.parent, ignore_errors=True)
        except Exception as err:
            print(f"    {RED}✗ Failed: {err}{RESET}")
            log_failed(eid, str(err))
            failed += 1

    print(f"\n  {'─' * 40}")
    print(f"  {GREEN}Updated:{RESET}       {updated}")
    print(f"  {GREEN}Up to date:{RESET}    {already_latest}")
    print(f"  {YELLOW}Skipped:{RESET}       {skipped}")
    print(f"  {RED}Failed:{RESET}        {failed}")

    _pause()


def action_update_selected(editor: str):
    """Show installed extensions and let user pick which to update."""
    clear_screen()
    print_header(f"Select Extensions to Update → {editor.capitalize()}")

    ext_dir = extensions_dir(editor)
    installed = list_installed_extensions(ext_dir)

    if not installed:
        print(f"  {YELLOW}No extensions found in: {ext_dir}{RESET}")
        _pause()
        return

    sorted_ids = sorted(installed.keys())
    options = [f"{eid}  (v{installed[eid]})" for eid in sorted_ids]

    indices = multi_select_menu(
        f"Select extensions to update — {editor.capitalize()}  (Esc to go back)",
        options,
    )

    if indices is None or len(indices) == 0:
        return

    # Confirm before proceeding
    selected_names = [sorted_ids[i] for i in indices]
    proceed = confirm_prompt(f"Update {len(selected_names)} selected extension(s)?")
    if not proceed:
        return

    clear_screen()
    print_header(f"Updating Selected Extensions → {editor.capitalize()}")

    init_logs()

    for idx in indices:
        eid = sorted_ids[idx]
        _sync_one(eid, editor, ext_dir)

    _pause()


def action_list_installed(editor: str):
    """List all installed extensions for the chosen editor."""
    clear_screen()
    print_header(f"Installed Extensions — {editor.capitalize()}")

    ext_dir = extensions_dir(editor)
    installed = list_installed_extensions(ext_dir)

    if not installed:
        print(f"  {YELLOW}No extensions found in: {ext_dir}{RESET}")
        _pause()
        return

    print(f"  {DIM}Directory: {ext_dir}{RESET}\n")
    for i, eid in enumerate(sorted(installed), 1):
        print(f"  {DIM}{i:3}.{RESET} {eid}  {DIM}v{installed[eid]}{RESET}")

    print(f"\n  {BOLD}Total: {len(installed)} extension(s){RESET}")
    _pause()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _sync_one(extension_id: str, editor: str, ext_dir: Path):
    """Sync a single extension (install or update)."""
    current = installed_version(extension_id, ext_dir)

    sys.stdout.write(f"  {extension_id} ... ")
    sys.stdout.flush()

    try:
        latest, vsix_url = latest_marketplace_info(extension_id)
    except Exception as err:
        print(f"{RED}error: {err}{RESET}")
        log_failed(extension_id, str(err))
        return

    if current == latest:
        print(f"{GREEN}already at v{latest}{RESET}")
        log_info(extension_id, f"Already up to date at {latest}")
        return

    status = f"v{current} → v{latest}" if current else f"new → v{latest}"
    print(f"{YELLOW}{status}{RESET}")

    try:
        vsix = download_vsix(vsix_url, extension_id)
        try:
            install_vsix(vsix, editor)
            action = "Updated" if current else "Installed"
            print(f"    {GREEN}✓ {action} to {latest}{RESET}")
            log_info(extension_id, f"{action} to {latest}")
        finally:
            shutil.rmtree(vsix.parent, ignore_errors=True)
    except Exception as err:
        print(f"    {RED}✗ Failed: {err}{RESET}")
        log_failed(extension_id, str(err))


def _pause():
    """Wait for any key before returning to menu."""
    print(f"\n  {DIM}Press any key to continue...{RESET}")
    _read_key()


# ---------------------------------------------------------------------------
# Main interactive loop
# ---------------------------------------------------------------------------
def main():
    # Allow non-interactive usage via command-line args for scripting
    if len(sys.argv) > 1:
        _main_cli()
        return

    # Interactive mode
    try:
        _interactive_loop()
    except KeyboardInterrupt:
        clear_screen()
        print(f"\n  {DIM}Goodbye.{RESET}\n")
        sys.exit(0)


def _interactive_loop():
    editor = None

    while True:
        # Step 1: Choose editor
        idx = select_menu(
            "VSCode Extension Installer",
            ["Cursor", "Kiro", "Exit"],
            ["Manage extensions for Cursor", "Manage extensions for Kiro", "Quit the program"],
        )

        if idx is None or idx == 2:
            clear_screen()
            print(f"\n  {DIM}Goodbye.{RESET}\n")
            return

        editor = SUPPORTED_EDITORS[idx]

        # Step 2: Choose action
        _editor_menu(editor)


def _editor_menu(editor: str):
    while True:
        action_idx = select_menu(
            f"{editor.capitalize()} — Choose Action",
            [
                "Install / Update Extensions",
                "Update All Installed",
                "Update Selected (pick from list)",
                "List Installed Extensions",
                "← Back to Editor Selection",
            ],
            [
                "Enter extension IDs or URLs to install/update",
                "Check all installed extensions against Marketplace",
                "Choose specific installed extensions to update",
                "Show all currently installed extensions",
                "Return to the previous menu",
            ],
        )

        if action_idx is None or action_idx == 4:
            return

        if action_idx == 0:
            action_install_extensions(editor)
        elif action_idx == 1:
            action_update_all(editor)
        elif action_idx == 2:
            action_update_selected(editor)
        elif action_idx == 3:
            action_list_installed(editor)


# ---------------------------------------------------------------------------
# Non-interactive CLI fallback (for scripting / CI)
# ---------------------------------------------------------------------------
def _main_cli():
    """Original argparse-based CLI for non-interactive use."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Install or update VS Code Marketplace extensions in Cursor or Kiro."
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
        help="Scan installed extensions and update those found on Marketplace",
    )
    parser.add_argument(
        "extensions",
        nargs="*",
        help="Extension IDs or Marketplace URLs",
    )

    args = parser.parse_args()
    init_logs()
    editor = args.editor.lower()

    if not args.extensions and not args.update_installed:
        parser.error("provide extension IDs/URLs or use --update-installed")

    if args.update_installed:
        ext_dir = extensions_dir(editor)
        installed = list_installed_extensions(ext_dir)
        if not installed:
            print(f"No installed extensions found in: {ext_dir}")
            return
        print(f"Checking {len(installed)} extension(s)...")
        for eid in sorted(installed):
            _sync_one(eid, editor, ext_dir)

    for ext in args.extensions:
        eid = parse_extension_id(ext)
        if "." not in eid:
            print(f"Skipping '{eid}' — use full ID (publisher.name)", file=sys.stderr)
            continue
        _sync_one(eid, editor, extensions_dir(editor))


if __name__ == "__main__":
    main()
