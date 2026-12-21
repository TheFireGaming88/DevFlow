"""What makes two check failures "the same way" (EXP-005)."""

from __future__ import annotations

from devflow.experience.patterns import Occurrence, Pattern, failure_key, pattern_statement


def test_a_linter_rule_id_is_the_key_whatever_the_file_or_name() -> None:
    a = failure_key("error[undefined_variable]: `foo` is not defined", 1)
    b = failure_key("src/x.luau:3:1: error[undefined_variable]: `bar` is not defined", 1)
    assert a == b == "error[undefined_variable]"
    assert failure_key("error[unused_variable]: `x` is assigned a value", 1) != a


def test_paths_quoted_names_and_numbers_are_blanked() -> None:
    assert failure_key("Diff in src/a.luau:", 1) == failure_key("Diff in src/b/c.luau:", 1)
    assert failure_key("Diff in init.luau:", 1) == "diff in <path>:"
    assert failure_key("Unknown global 'foo'", 1) == failure_key('Unknown global "bar"', 1)
    assert failure_key("timed out after 30s", None) == failure_key("timed out after 120s", None)
    assert failure_key("could not write {tmp}/build.rbxl", 1) == "could not write <path>"


def test_different_messages_stay_different() -> None:
    assert failure_key("FAILED tests/test_a.py::test_one - assert 1 == 2", 1) != failure_key(
        "FAILED tests/test_a.py::test_two - assert 1 == 2", 1
    )


def test_no_output_falls_back_to_the_exit_code() -> None:
    assert failure_key(None, 2) == "exit 2"
    assert failure_key("  ", 2) == failure_key(None, 2)
    assert failure_key(None, 2) != failure_key(None, 1)


def test_statement_counts_tasks_and_corrections() -> None:
    p = Pattern("selene src", "error[x]")
    p.occurrences = [Occurrence("task_a", "lint", "error[x]: y", 1, fixed=True)]
    assert pattern_statement(p, "error[x]: y").endswith("corrected it each time.")
    p.occurrences.append(Occurrence("task_b", "lint", "error[x]: z", 1))
    text = pattern_statement(p, "error[x]: z")
    assert text == (
        "The check `selene src` failed the same way in 2 tasks of this project: error[x]: z. "
        "A DevFlow fix round corrected it in 1 of them."
    )
