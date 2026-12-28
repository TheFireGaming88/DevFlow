# Installing DevFlow and connecting Roblox Studio and Maya

## Windows

1. Open **DevFlow-Setup-<version>.exe**. No administrator rights are needed. It is not signed:
   if SmartScreen warns, choose **More info > Run anyway**.
2. Start **DevFlow**. The first screen opens Claude Code's own installer and sign-in for you.
   DevFlow uses that sign-in and stores no Claude credentials.
3. Programs go to `%LOCALAPPDATA%\Programs\DevFlow`, data to `%LOCALAPPDATA%\DevFlow`. Run a
   newer setup program to update. Remove it in Windows' settings; the data stays.
   An update asks nothing. From 1.1.0 on it also offers to close an open DevFlow, which it
   never does while a task runs; with 1.0.0 open, close its window yourself. Before a new
   version changes the database it keeps a copy, `backups\devflow-before-<version>.db` in
   the data folder.
   When there is a newer Claude Code, a button above the navigation installs it
   (`check_updates` under `[claude_cli]` turns the check off).
4. Closing the window stops DevFlow, after any task still running. Open it again to answer a
   question that is waiting.

Recommended: Git (reviewing and undoing a task's changes) and Node.js (searching skills.sh).

## macOS and Linux

You need Python 3.11 or newer and [Claude Code](https://code.claude.com/docs/en/setup), signed
in with `claude auth login`. Extract the ZIP, run `sh install.sh` in its folder, then
`devflow app`.

## Roblox Studio (Windows and macOS)

In Studio: **Assistant > ... > Manage MCP Servers > Enable Studio as MCP server**, and
open your place. In DevFlow: **Projects > Connect Roblox Studio**, or
`devflow connect roblox-studio --project NAME`. Once is enough: DevFlow keeps the connection ready
while it is open and connects your other projects when they need it. Tools that only read run by themselves;
the others ask you first.

## Maya

Two separate connections; use either or both.

- **Changing the scene, `maya-scripts`.** **Projects > Maya scripting > Connect**, turn on
  **Open the connection when Maya starts** and restart Maya, or
  `devflow connect maya-scripts --project NAME --at-startup`. Each script waits for your
  approval and is one undo step in Maya. The port has no password: while it is open, any
  program on the computer can run code in Maya. To open it only when needed, leave the option
  off and run this on a Python tab of the Script Editor:
  `import maya.cmds as cmds; cmds.commandPort(name="127.0.0.1:7002", sourceType="python")`.
  Close it with
  `import maya.cmds as cmds; cmds.commandPort(name="127.0.0.1:7002", close=True)`.
- **Reading the scene, `maya`.** Autodesk's own server in Maya 2027.3 and later: enable it
  in **Preferences > MCP**, copy the **mcp.json entry**, then
  **Projects > Connect Maya 2027** or `devflow connect maya --project NAME`. Autodesk
  documents that its script tools do not work with Claude Code in the terminal.

## When something does not work

`devflow doctor --connect` checks Python, Git, the data folder, Claude Code and its login,
and contacts the connected applications. Logs are in the `logs` folder of the data folder.

A task that seems to stand still before Claude answers: **Show details** says what it waits for
(the copy of the files, for a minute at most, or the start of Claude Code and the applications
that do not answer). **Stop** always works, within about half a minute at most.

## What was verified

The test suite runs on Windows, macOS and Linux, and the installer is run on Windows. The
Studio and Maya connections follow the official documentation and are tested against
stand-ins, never against the real applications.
