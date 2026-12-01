import os
import sys
from unittest import mock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from curiousj_framekit import remote  # noqa: E402


@pytest.fixture(autouse=True)
def no_ssh_to_a_real_frame(request):
    """On a PC, cjf sends a Frame command over ssh: a test that reaches
    that without saying where it runs would run its command on a real
    Frame. test_remote tests the sending itself, with ssh mocked."""
    if request.module.__name__ == "test_remote":
        yield
        return
    refuse = AssertionError("this test would ssh to a Frame: pin where.is_pc, or mock remote.forward")
    with mock.patch.object(remote, "forward", side_effect=refuse):
        yield
