# Changelog

## 1.0.0rc1 (2026-12-22)

First downloadable release. It is a candidate because the Roblox Studio and Maya
connections have not met the real applications yet.

- Connect Roblox Studio, Maya's own MCP server and Maya scripting to a project from the
  web chat or with `devflow connect`, with a real connection test.
- Tool policy per MCP server: ask for every tool, run those that only read, or run all.
- Scripts for Maya are shown and approved one by one while the task waits.
- `devflow doctor` checks the installation and says how to correct it.
- Installers for Windows, macOS and Linux; shortcuts on Windows; uninstaller on Windows.
- `devflow serve` prepares or updates the data folder itself and backs up an older
  database before changing it.
- Windows: Claude Code installed through npm works, line endings survive a revert,
  running tasks are recognized after a restart. Tests run on Windows, macOS and Linux.

## 0.1.0

Development version: tasks, workflows, chat, context, lessons, research, routines, Luau
project checks. See `IMPLEMENTATION_STATUS.md`.
