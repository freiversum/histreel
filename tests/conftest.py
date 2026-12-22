import pytest

from histreel import i18n


@pytest.fixture(autouse=True)
def german(monkeypatch):
    """Alle Tests laufen deutsch, egal wie der Rechner eingestellt ist."""
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    i18n.set_language("de")
    yield
    i18n.set_language("de")


@pytest.fixture(autouse=True)
def no_external_programs(monkeypatch):
    """Ohne installiertes gitleaks/tealdeer, sonst zählt jeder Rechner anders."""
    from histreel import external
    monkeypatch.setattr(external, "find", lambda name: None)
    from histreel import facts
    monkeypatch.setattr(facts, "installed_better", lambda: [])
