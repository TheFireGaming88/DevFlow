"""A small stdio MCP server for tests of DevFlow's connection check.

Usage: fake_mcp.py [ok|crash|silent|noisy|nothing-open]; its tools carry Roblox Studio's names.
"""

import json
import sys
import time

TOOLS = [
    {"name": "list_roblox_studios", "description": "Lists Studio", "inputSchema": {}},
    {"name": "script_read", "annotations": {"readOnlyHint": True}, "inputSchema": {}},
    {"name": "screen_capture", "annotations": {"readOnlyHint": False}, "inputSchema": {}},
    {"name": "execute_luau", "annotations": {"readOnlyHint": False}, "inputSchema": {}},
]


def send(message):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
    sys.stdout.flush()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "ok"
    if mode == "crash":
        sys.stderr.write("Studio is not installed\n")
        return 3
    if mode == "noisy":
        print("starting up...", flush=True)
        send({"id": "s1", "method": "roots/list"})
    for line in sys.stdin:
        message = json.loads(line)
        method, request_id = message.get("method"), message.get("id")
        if mode == "silent":
            time.sleep(60)
        if method == "initialize":
            info = {"name": "fake-studio", "version": "1.2"}
            send(
                {
                    "id": request_id,
                    "result": {
                        "protocolVersion": message["params"]["protocolVersion"],
                        "capabilities": {"tools": {}},
                        "serverInfo": info,
                    },
                }
            )
        elif method == "tools/list":
            if not message["params"].get("cursor"):
                send({"id": request_id, "result": {"tools": TOOLS[:2], "nextCursor": "p2"}})
            else:
                send({"id": request_id, "result": {"tools": TOOLS[2:]}})
        elif method == "tools/call":
            said = '{"studios": []}' if mode == "nothing-open" else "Place1 (id 7)"
            text = {"type": "text", "text": said}
            send({"id": request_id, "result": {"content": [text], "isError": False}})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
