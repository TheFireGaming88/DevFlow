"""Test double for the `claude` CLI. Never shipped or used as a runtime.

It answers the probes DevFlow makes (--version, --help, auth status) and, for a run,
records its argv, selected environment variables, and stdin, then replays a recorded
stream-json fixture. Behaviour is chosen through FAKE_CLAUDE_* environment variables
because DevFlow passes its own environment through to the child.
FAKE_CLAUDE_SEQUENCE (comma-separated fixtures) replays a different fixture per run.
FAKE_CLAUDE_WRITES (JSON: {"<call number>": {"<relative path>": "<content>"}}) writes
files into the working directory on that call, standing in for the edits a real run
makes, so DevFlow's own checks have something real to check.
"""

import json
import os
import signal
import sys
import time

HELP = """Usage: claude [options] [command] [prompt]
  -p, --print  --output-format <format>  --verbose  --model <model>  --effort <level>
  --permission-mode <mode>  --permission-prompts <target>  --allowedTools <tools...>
  --disallowedTools <tools...>  --resume <session-id>  --json-schema <schema>
  --append-system-prompt <prompt>  --strict-mcp-config  --mcp-config <configs...>
  --fallback-model <model>
"""

# DevFlow stops the CLI with SIGINT, or CTRL_BREAK on Windows.
STOP_SIGNALS = [signal.SIGINT] + ([signal.SIGBREAK] if hasattr(signal, "SIGBREAK") else [])

ENV_KEYS = [
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_EFFORT_LEVEL",
    "CLAUDE_CODE_USE_BEDROCK",
    "KEEP_ME",
]


def _mcp_config(args):
    """The --mcp-config file as the run saw it (content and permission bits)."""
    if "--mcp-config" not in args:
        return None
    path = args[args.index("--mcp-config") + 1]
    with open(path, encoding="utf-8") as fh:
        content = json.load(fh)
    return {"path": path, "mode": oct(os.stat(path).st_mode & 0o777), "content": content}


# DevFlow's small calls before a task: reading the request and comparing skills. They are
# answered from FAKE_CLAUDE_INTAKE and FAKE_CLAUDE_PICKS (JSON), and fail when unset, so
# that tests about the work itself see only the calls that do the work.
HELPERS = {
    "You sort requests for DevFlow": "FAKE_CLAUDE_INTAKE",
    "You help the user of DevFlow choose agent skills": "FAKE_CLAUDE_PICKS",
}


def _helper_call(args):
    text = " ".join(args)
    return next((env for start, env in HELPERS.items() if start in text), None)


def _answer(env: str, stdin: str) -> int:
    answer = os.environ.get(env)
    if not answer:
        print("no answer configured", file=sys.stderr)
        return 1
    log = os.environ.get("FAKE_CLAUDE_HELPER_RECORD")
    if log:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"for": env, "argv": sys.argv[1:], "stdin": stdin}) + "\n")
    init = {
        "type": "system",
        "subtype": "init",
        "session_id": "helper",
        "model": "claude-haiku-5-5",
        "apiKeySource": "none",
    }
    result = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": "",
        "session_id": "helper",
        "structured_output": json.loads(answer),
        "modelUsage": {"claude-haiku-5-5": {"inputTokens": 1, "outputTokens": 1}},
        "permission_denials": [],
    }
    print(json.dumps(init), flush=True)
    print(json.dumps(result), flush=True)
    return 0


def main() -> int:
    args = sys.argv[1:]
    installed = os.environ.get("FAKE_CLAUDE_INSTALLED")  # a file: the version, once updated
    if args == ["--version"]:
        if installed and os.path.exists(installed):
            with open(installed, encoding="utf-8") as fh:
                print(f"{fh.read()} (Claude Code)")
            return 0
        print(os.environ.get("FAKE_CLAUDE_VERSION", "2.1.353 (Claude Code)"))
        return 0
    if args == ["update"]:
        newest = os.environ.get("FAKE_CLAUDE_NEWEST")
        print("Checking for updates to latest version...", flush=True)
        if not newest:
            print("\x1b[31mError: Failed to install native update\x1b[0m", file=sys.stderr)
            return 1
        with open(installed, "w", encoding="utf-8") as fh:
            fh.write(newest)
        print(f"Successfully updated from 2.1.353 to version {newest}")
        return 0
    if args == ["--help"]:
        print(os.environ.get("FAKE_CLAUDE_HELP", HELP))
        return 0
    if args[:2] == ["auth", "status"]:
        logged_in = os.environ.get("FAKE_CLAUDE_LOGGED_IN", "1") == "1"
        print(
            json.dumps(
                {
                    "loggedIn": logged_in,
                    "authMethod": "oauth_token",
                    "apiProvider": "firstParty",
                    "configDirectory": "/secret/dir",
                }
            )
        )
        return 0
    stdin = sys.stdin.read()
    helper = _helper_call(args)
    if helper is not None:
        return _answer(helper, stdin)
    record = os.environ.get("FAKE_CLAUDE_RECORD")
    if record:
        with open(record, "a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "argv": args,
                        "stdin": stdin,
                        "cwd": os.getcwd(),
                        "env": {k: os.environ.get(k) for k in ENV_KEYS},
                        "mcp_config": _mcp_config(args),
                    }
                )
                + "\n"
            )
    mode = os.environ.get("FAKE_CLAUDE_MODE", "replay")
    fixture = os.environ.get("FAKE_CLAUDE_FIXTURE")
    if mode == "hang":
        interrupted = {"flag": False}

        def on_int(signum, frame):
            interrupted["flag"] = True

        for name in STOP_SIGNALS:
            signal.signal(name, on_int)
        print(
            json.dumps(
                {
                    "type": "system",
                    "subtype": "init",
                    "session_id": "hang-session",
                    "model": "claude-haiku-5-5",
                    "apiKeySource": "none",
                }
            ),
            flush=True,
        )
        deadline = time.time() + 30
        while not interrupted["flag"] and time.time() < deadline:
            time.sleep(0.05)
        print(
            json.dumps(
                {
                    "type": "result",
                    "subtype": "success",
                    "is_error": False,
                    "result": "stopped",
                    "session_id": "hang-session",
                    "terminal_reason": "interrupted",
                    "permission_denials": [],
                }
            ),
            flush=True,
        )
        return 0
    if mode == "ignore_int":
        for name in STOP_SIGNALS:
            signal.signal(name, lambda *_: None)
        print(
            json.dumps(
                {
                    "type": "system",
                    "subtype": "init",
                    "session_id": "stubborn",
                    "model": "claude-haiku-5-5",
                    "apiKeySource": "none",
                }
            ),
            flush=True,
        )
        time.sleep(60)
        return 0
    if mode == "garbage":
        print("this is not json", flush=True)
        sys.stderr.write("fatal: something broke token=sk-ant-oat01-abcdefghijklmnopqrstuv\n")
        return 3
    gate = os.environ.get("FAKE_CLAUDE_GATE")
    if gate:
        # Hold the run until the test creates the gate file (deterministic overlap).
        deadline = time.time() + 30
        while not os.path.exists(gate) and time.time() < deadline:
            time.sleep(0.02)
    writes = os.environ.get("FAKE_CLAUDE_WRITES")
    if writes and record:
        with open(record, encoding="utf-8") as fh:
            call = sum(1 for _ in fh)
        for rel, content in json.loads(writes).get(str(call), {}).items():
            with open(os.path.join(os.getcwd(), rel), "w", encoding="utf-8") as out:
                out.write(content)
    sequence = os.environ.get("FAKE_CLAUDE_SEQUENCE")
    if sequence and record:
        # One fixture per run, in order (the last repeats): the n-th recorded call
        # replays the n-th fixture.
        fixtures = sequence.split(",")
        with open(record, encoding="utf-8") as fh:
            calls = sum(1 for _ in fh)
        fixture = fixtures[min(calls, len(fixtures)) - 1]
    if fixture:
        with open(fixture, encoding="utf-8") as fh:
            for line in fh:
                sys.stdout.write(line)
                sys.stdout.flush()
    stderr_file = os.environ.get("FAKE_CLAUDE_STDERR")
    if stderr_file:
        with open(stderr_file, encoding="utf-8") as fh:
            sys.stderr.write(fh.read())
    return int(os.environ.get("FAKE_CLAUDE_EXIT", "0"))


if __name__ == "__main__":
    # The real CLI reads and writes UTF-8 whatever the console's code page is.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
