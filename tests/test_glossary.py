from subgloss.glossary import Glossary, available_seeds, is_cognate


def test_seed_loaded(tmp_path):
    g = Glossary(tmp_path / "es-ES.json", "es-ES")
    assert len(g) > 20000
    assert g.get("bode")["l"] == 1
    assert (tmp_path / "es-ES.json").exists()


def test_unknown_language_starts_empty(tmp_path):
    g = Glossary(tmp_path / "xx.json", "xx")
    assert len(g) == 0
    g.update({"bode": {"l": 1, "g": "x"}})
    assert Glossary(tmp_path / "xx.json", "xx").get("bode") == {"l": 1, "g": "x"}


def test_seeds_listed():
    assert "es-ES" in available_seeds()


def test_cognates():
    assert is_cognate("decoherence", "decoherencia")
    assert is_cognate("abominable", "abominable, horrible")
    assert not is_cognate("bode", "augurar")
    assert not is_cognate("wharf", "muelle")
