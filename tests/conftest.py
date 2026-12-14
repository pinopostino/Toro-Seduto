import pytest

from toro import run


@pytest.fixture(autouse=True)
def agents_off_in_tests(monkeypatch):
    monkeypatch.setattr(run, "_agent_pass", lambda **kwargs: None)
