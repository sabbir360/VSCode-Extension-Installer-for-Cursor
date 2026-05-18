# VSCode Extension Installer for Cursor & Kiro

Install or update VS Code Marketplace extensions directly in **Cursor** or **Kiro** from extension IDs or Marketplace URLs. Works on **macOS**, **Linux**, and **Windows**.

## What this script does

- Checks the latest version of an extension on the VS Code Marketplace
- Detects the version currently installed in the target editor (Cursor or Kiro)
- Downloads the `.vsix` package when an update is needed
- Installs or updates the extension through the editor's CLI
- Can scan all currently installed extensions and update outdated ones

Script file: `installer.py`

## Requirements

- Python 3.8+ (standard library only, no extra packages required)
- Cursor or Kiro installed
- The editor's CLI (`cursor` or `kiro`) available in your terminal `PATH`
- Internet access (to query/download from Marketplace)

## Enable the editor CLI (one-time)

If the CLI is not available in your terminal:

1. Open the editor (Cursor or Kiro)
2. Open Command Palette (`Cmd+Shift+P` on macOS, `Ctrl+Shift+P` on Windows/Linux)
3. Run: **Shell Command: Install '&lt;editor&gt;' command in PATH**

Then verify:

```bash
# macOS / Linux
cursor --version
kiro --version

# Windows (PowerShell or CMD)
cursor --version
kiro --version
```

## Usage

Use `--editor` to choose the target. Defaults to `cursor` if omitted.

```
python3 installer.py [-h] [--editor {cursor,kiro}] [--update-installed] [extensions ...]
```

> **Windows note:** Use `python` instead of `python3` if that's how Python is available on your system.

### Install or update specific extensions

```bash
# Cursor (default)
python3 installer.py ms-python.python

# Kiro
python3 installer.py --editor kiro ms-python.python
```

### Multiple extensions at once

```bash
python3 installer.py --editor kiro ms-python.python ms-toolsai.jupyter esbenp.prettier-vscode
```

### Using Marketplace URLs

```bash
python3 installer.py --editor cursor "https://marketplace.visualstudio.com/items?itemName=ms-python.python"
```

### Update all installed extensions

Scan all extensions currently installed in the target editor and update those found on the Marketplace:

```bash
# Update all Cursor extensions
python3 installer.py --update-installed

# Update all Kiro extensions
python3 installer.py --editor kiro --update-installed
```

### Combine both modes

```bash
python3 installer.py --editor kiro --update-installed ms-python.python
```

## How extension input works

- Accepts full extension IDs like `publisher.name`
- Accepts Marketplace URL containing `itemName=publisher.name`
- Rejects short names (for example, `python`) because full IDs are required

## Typical output

- Shows installed version in the target editor
- Shows latest Marketplace version
- Prints whether it was already up to date, installed, or updated
- Prints failures per extension without stopping the whole batch
- In `--update-installed` mode, prints a final summary (updated, skipped, failed)

## Log files

Each run creates timestamped entries in the current working directory:

- `info.log`: successful installs/updates and already up-to-date checks
- `warning.log`: warnings such as extensions skipped because they are not on Marketplace
- `failed.log`: failed extensions and error details

Each entry is written in a readable block format:

```text
[2026-05-06T13:40:12]
Extension: ms-python.python
Status: SUCCESS
Message:
  Updated to 2026.5.2026042602
------------------------------------------------------------------------
```

## Extensions directory by OS and editor

| OS      | Cursor                              | Kiro                              |
|---------|-------------------------------------|-----------------------------------|
| macOS   | `~/.cursor/extensions`              | `~/.kiro/extensions`              |
| Linux   | `~/.cursor/extensions`              | `~/.kiro/extensions`              |
| Windows | `%USERPROFILE%\.cursor\extensions`  | `%USERPROFILE%\.kiro\extensions`  |

## Platform notes

- **macOS/Linux**: The script uses `~/` (home directory) for extension paths.
- **Windows**: Uses `%USERPROFILE%` environment variable. The CLI may be registered as `cursor.cmd` or `kiro.cmd` — the script handles both `.exe` and `.cmd` variants automatically via `shutil.which()`.
- **CLI detection**: On all platforms, the script searches `PATH` for the editor binary. On Windows, `PATHEXT` extensions (`.cmd`, `.exe`, `.bat`) are checked automatically.
- **Shell handling**: On Windows, `.cmd`/`.bat` wrappers are executed with `shell=True` as required by the OS.

## Troubleshooting

- **`Cursor CLI not found` / `Kiro CLI not found`**: install the CLI via Command Palette as described above
- **`Extension not found on VS Code Marketplace`**: verify extension ID spelling
- **Network/timeouts**: retry and ensure Marketplace access is not blocked
- **Windows `python3` not found**: use `python` instead, or ensure Python is in your PATH
- **Permission errors on Linux/macOS**: ensure you have write access to the extensions directory
