"""The one output line a failed check's summary shows."""

from __future__ import annotations

from devflow.orchestrator.workflow_runner import telling_line

# selene 0.33.0 `--color Never` output for an undefined global, as captured.
SELENE = """error[undefined_variable]: `playerCount` is not defined
  ┌─ src/Main.client.luau:2:7
  │
2 │ print(playerCount)
  │       ^^^^^^^^^^^

Results:
1 errors
0 warnings
0 parse errors
"""


def test_the_error_line_wins_over_the_counts() -> None:
    assert telling_line(SELENE) == "error[undefined_variable]: `playerCount` is not defined"


def test_pytest_failed_line_and_plain_error_prefix() -> None:
    out = (
        "....F\n=== short test summary info ===\n"
        "FAILED t.py::test_x - assert 1 == 2\n1 failed in 0.1s\n"
    )
    assert telling_line(out) == "FAILED t.py::test_x - assert 1 == 2"
    assert telling_line("building\nError: config not found\n") == "Error: config not found"
    assert telling_line("Diff in src/a.luau:\n-x\n+y\n") == "Diff in src/a.luau:"


def test_falls_back_to_the_last_line() -> None:
    tb = 'Traceback (most recent call last):\n  File "x"\nAssertionError: boom\n'
    assert telling_line(tb) == "AssertionError: boom"
    assert telling_line("0 errors\n2 warnings\n") == "2 warnings"
    assert telling_line("  \n") is None
