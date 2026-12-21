import pytest

from trader import main as m


@pytest.fixture(autouse=True)
def no_network_context(monkeypatch):
    """Committee context sources are live HTTP; tests that need them stub them explicitly."""
    monkeypatch.setattr(m.BotV2, "_fear_greed", staticmethod(lambda: None))
    monkeypatch.setattr(m.BotV2, "_news", staticmethod(lambda: []))
    monkeypatch.setattr(m.BotV2, "_venues", staticmethod(lambda symbol, price: {}))
