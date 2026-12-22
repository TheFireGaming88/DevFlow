# Installing DevFlow and connecting Roblox Studio and Maya

## Requirements

- 64-bit Python 3.11 or newer (on Windows the installer offers it through winget).
- [Claude Code](https://code.claude.com/docs/en/setup), signed in with `claude auth login`.
  DevFlow uses that login and stores no Claude credentials.
- Git, recommended: reviewing and reverting a task's changes needs it.

## Windows

1. Extract the whole ZIP, then double-click **Install DevFlow.cmd**. No administrator
   rights are needed. Programs go to `%LOCALAPPDATA%\Programs\DevFlow`, data to
   `%LOCALAPPDATA%\DevFlow`. Run a newer ZIP's installer to update; data is kept.
2. Start **DevFlow** from the Start menu, or run `devflow serve --open`.
3. To remove it:
   `powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Programs\DevFlow\uninstall.ps1"`

## macOS and Linux

Run `sh install.sh` in the extracted folder, then `devflow serve --open`.

## Roblox Studio (Windows and macOS)

In Studio: **Assistant > ... > Manage MCP Servers > Enable Studio as MCP server**, and
open your place. In DevFlow: **Projects > Connect Roblox Studio**, or
`devflow connect roblox-studio --project NAME`. Tools that only read run by themselves;
the others ask you first.

## Maya

Two separate connections; use either or both.

- **Changing the scene, `maya-scripts`.** On a Python tab of Maya's Script Editor run
  `import maya.cmds as cmds; cmds.commandPort(name="127.0.0.1:7002", sourceType="python")`,
  then **Projects > Connect Maya scripting (DevFlow)** or
  `devflow connect maya-scripts --project NAME`. Each script waits for your approval and
  is one undo step in Maya. The port has no password: while it is open, any program on
  the computer can run code in Maya. Close it with
  `import maya.cmds as cmds; cmds.commandPort(name="127.0.0.1:7002", close=True)`.
- **Reading the scene, `maya`.** Autodesk's own server in Maya 2027.3 and later: enable it
  in **Preferences > MCP**, copy the **mcp.json entry**, then
  **Projects > Connect Maya 2027** or `devflow connect maya --project NAME`. Autodesk
  documents that its script tools do not work with Claude Code in the terminal.

## When something does not work

`devflow doctor --connect` checks Python, Git, the data folder, Claude Code and its login,
and contacts the connected applications. Logs are in the `logs` folder of the data folder.

## What was verified

The test suite runs on Windows, macOS and Linux, and the installer is run on Windows. The
Studio and Maya connections follow the official documentation and are tested against
stand-ins, never against the real applications.
