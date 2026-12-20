from devflow.core.clock import utcnow_iso
from devflow.core.ids import is_valid_id, new_id


def test_new_id_shape_and_prefix() -> None:
    value = new_id("task")
    assert is_valid_id(value, "task")
    assert not is_valid_id(value, "prj")
    assert len(value) == len("task_") + 26


def test_ids_are_time_sortable() -> None:
    ids = [new_id("x") for _ in range(200)]
    # Same-millisecond ids may tie on the time part, but later milliseconds sort later.
    assert ids[0][:12] <= ids[-1][:12]


def test_invalid_prefix_rejected() -> None:
    import pytest

    with pytest.raises(ValueError):
        new_id("Bad-Prefix")


def test_utcnow_iso_is_utc() -> None:
    assert utcnow_iso().endswith("+00:00")
