import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / "bench")]


@pytest.fixture(autouse=True)
def environment():
    """The command line sets the number of threads for its own process; the other tests keep theirs"""
    before = dict(os.environ)
    yield
    os.environ.clear()
    os.environ.update(before)
