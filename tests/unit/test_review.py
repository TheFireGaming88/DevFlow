import pytest

from devflow.orchestrator.review import is_go_ahead


@pytest.mark.parametrize(
    "answer", ["go ahead", "Go ahead!", "  OK ", "yes.", "LGTM", "procedi", "Sì", "run it"]
)
def test_plain_approvals_run_the_plan(answer: str) -> None:
    assert is_go_ahead(answer)


@pytest.mark.parametrize(
    "answer",
    ["go ahead but use a corgi", "no", "yes, and add a tail", "use a corgi shape", "", "ok?? wait"],
)
def test_anything_else_asks_for_changes(answer: str) -> None:
    assert not is_go_ahead(answer)
