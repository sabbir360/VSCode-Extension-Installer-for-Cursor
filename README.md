# VSCode Extension Installer for Cursor & Kiro

Interactive, keyboard-driven installer for extensions from the **VS Code Marketplace** and **Open VSX** in **Cursor** or **Kiro**. Works on **macOS**, **Linux**, and **Windows**.

## Features

- **Interactive menu** — navigate with arrow keys, no typing required for selections
- **Multi-select** — pick specific extensions to update from a list
- **Batch update** — update all installed extensions in one go
- **Dual registries** — looks up extensions on VS Code Marketplace and Open VSX
- **Compatibility guard** — skips updates when the latest release requires a newer VS Code engine than your editor supports
- **Cross-platform** — works on macOS, Linux, and Windows
- **Multi-editor** — supports both Cursor and Kiro
- **CLI fallback** — pass arguments for scripting/CI use (non-interactive)

## Requirements

- Python 3.8+ (standard library only, no extra packages)
- Cursor or Kiro installed
- The editor's CLI (`cursor` or `kiro`) available in your terminal `PATH`
- Internet access (to query/download from VS Code Marketplace and Open VSX)

## Enable the editor CLI (one-time)

1. Open the editor (Cursor or Kiro)
2. Open Command Palette (`Cmd+Shift+P` on macOS, `Ctrl+Shift+P` on Windows/Linux)
3. Run: **Shell Command: Install '&lt;editor&gt;' command in PATH**

Verify:

```bash
cursor --version
kiro --version
```

## Usage

### Interactive mode (default)

Just run the script with no arguments:

```bash
python3 installer.py
```

> **Windows:** Use `python` if `python3` is not available.

You'll see a keyboard-driven menu:

```
──────────────────────────────────────────────────────
  VSCode Extension Installer
──────────────────────────────────────────────────────

  ▸ Cursor       — Manage extensions for Cursor
    Kiro         — Manage extensions for Kiro
    Exit         — Quit the program

  ↑/↓ Navigate  │  Enter Select  │  q/Esc Quit
```

After choosing an editor, you get the action menu:

```
  ▸ Install / Update Extensions      — Enter extension IDs or URLs
    Update All Installed              — Check all against Marketplace and Open VSX
    Update Selected (pick from list)  — Choose specific extensions
    List Installed Extensions         — Show all currently installed
    ← Back to Editor Selection        — Return to previous menu
```

#### Keyboard controls

| Key | Action |
|-----|--------|
| ↑ / ↓ | Navigate options |
| Enter | Select / Confirm |
| Space | Toggle selection (multi-select) |
| a | Select all / Deselect all (multi-select) |
| q / Esc | Go back / Quit |

### Non-interactive mode (CLI)

Pass arguments to skip the interactive menu (useful for scripts and CI):

```bash
# Install specific extensions in Cursor
python3 installer.py ms-python.python esbenp.prettier-vscode

# Install in Kiro
python3 installer.py --editor kiro ms-python.python

# Update all installed extensions
python3 installer.py --update-installed

# Update all Kiro extensions
python3 installer.py --editor kiro --update-installed

# Marketplace or Open VSX URLs work too
python3 installer.py "https://marketplace.visualstudio.com/items?itemName=ms-python.python"
python3 installer.py "https://open-vsx.org/extension/ms-python/python"
```

## How extension input works

- Accepts full extension IDs like `publisher.name`
- Accepts VS Code Marketplace URLs containing `itemName=publisher.name`
- Accepts Open VSX URLs like `https://open-vsx.org/extension/publisher/name`
- Rejects short names (e.g., `python`) — full IDs are required

When an extension exists on both registries, the installer picks the newest **compatible** release. If the latest version on either registry requires a newer VS Code engine than your editor provides, the update is skipped (logged to `warning.log`) instead of forcing an incompatible install.

## Log files

Each run creates timestamped entries in the current working directory:

| File | Contents |
|------|----------|
| `info.log` | Successful installs/updates and up-to-date checks |
| `warning.log` | Extensions skipped (not found, incompatible, etc.) |
| `failed.log` | Failed extensions with error details |

Format:

```text
[2026-05-06T13:40:12]
Extension: ms-python.python
Status: SUCCESS
Message:
  Updated to 2026.5.2026042602
------------------------------------------------------------------------
```

## Extensions directory by OS and editor

| OS | Cursor | Kiro |
|----|--------|------|
| macOS | `~/.cursor/extensions` | `~/.kiro/extensions` |
| Linux | `~/.cursor/extensions` | `~/.kiro/extensions` |
| Windows | `%USERPROFILE%\.cursor\extensions` | `%USERPROFILE%\.kiro\extensions` |

## Platform notes

- **macOS/Linux**: Uses `termios`/`tty` for raw keyboard input (no dependencies).
- **Windows**: Uses `msvcrt` for keyboard input (built-in).
- **CLI detection**: `shutil.which()` finds the editor binary. On Windows, PATHEXT extensions (`.cmd`, `.exe`, `.bat`) are checked automatically.
- **Shell handling**: On Windows, `.cmd`/`.bat` wrappers are executed with `shell=True`.

## Troubleshooting

- **`Cursor CLI not found` / `Kiro CLI not found`**: Install the CLI via Command Palette
- **`Extension not found on VS Code Marketplace or Open VSX`**: Verify extension ID spelling
- **Incompatible / skipped update**: The latest release needs a newer VS Code engine; your current version is left installed
- **Network/timeouts**: Retry; ensure Marketplace access is not blocked
- **Windows `python3` not found**: Use `python` instead
- **Arrow keys not working**: Ensure your terminal supports ANSI escape sequences
