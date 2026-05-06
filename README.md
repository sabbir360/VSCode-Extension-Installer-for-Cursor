# VSCode Extension Installer for Cursor

Install or update VS Code Marketplace extensions directly in Cursor from extension IDs or Marketplace URLs.

## What this script does

- Checks the latest version of an extension on the VS Code Marketplace
- Detects the version currently installed in Cursor
- Downloads the `.vsix` package when an update is needed
- Installs or updates the extension through the Cursor CLI
- Can scan all currently installed Cursor extensions and update outdated ones

Script file: `installer.py`

## Requirements

- Python 3.8+ (standard library only, no extra packages required)
- Cursor installed
- Cursor CLI (`cursor`) available in your terminal `PATH`
- Internet access (to query/download from Marketplace)

## Enable Cursor CLI (one-time)

If `cursor` is not available in terminal:

1. Open Cursor
2. Open Command Palette
3. Run: **Shell Command: Install 'cursor' command in PATH**

Then verify:

```bash
cursor --version
```

## Run

From this folder:

```bash
python3 installer.py ms-python.python
```

Install/update multiple extensions at once:

```bash
python3 installer.py ms-python.python ms-toolsai.jupyter esbenp.prettier-vscode
```

You can also pass Marketplace URLs:

```bash
python3 installer.py "https://marketplace.visualstudio.com/items?itemName=ms-python.python"
```

Update all installed Cursor extensions that exist on VS Code Marketplace:

```bash
python3 installer.py --update-installed
```

You can combine both modes:

```bash
python3 installer.py --update-installed ms-python.python
```

## How extension input works

- Accepts full extension IDs like `publisher.name`
- Accepts Marketplace URL containing `itemName=publisher.name`
- Rejects short names (for example, `python`) because full IDs are required

## Typical output

- Shows installed version in Cursor
- Shows latest Marketplace version
- Prints whether it was already up to date, installed, or updated
- Prints failures per extension without stopping the whole batch
- In `--update-installed` mode, prints a final summary (updated, skipped, failed)

## Log files

Each run appends timestamped entries in the current working directory:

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

## Notes

- On macOS/Linux, Cursor extensions are checked under `~/.cursor/extensions`
- On Windows, Cursor extensions are checked under `%USERPROFILE%\.cursor\extensions`

## Troubleshooting

- **`Cursor CLI not found`**: install CLI via Command Palette as described above
- **`Extension not found on VS Code Marketplace`**: verify extension ID spelling
- **Network/timeouts**: retry and ensure Marketplace access is not blocked

