"""Checks of the suite's own fixtures."""

import sys

import pytest

from tests.conftest import TEST_OUTPUT_LOCK


@pytest.mark.skipif(sys.platform == "win32", reason="no fcntl")
def test_session_holds_test_output_lock():
    """A second session blocks on the lock instead of wiping the shared tree."""
    import fcntl

    with open(TEST_OUTPUT_LOCK) as other:
        with pytest.raises(BlockingIOError):
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
