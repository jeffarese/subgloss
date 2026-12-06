import pytest

from subgloss.config import ConfigError, language_name, load


def test_defaults(tmp_path):
    c = load(environ={"SUBGLOSS_DATA_DIR": str(tmp_path)})
    assert c.levels == [1, 2, 3]
    assert c.file_name(1) == "hints-rare"
    assert c.native_name == "Spanish (Spain)"


def test_file_and_env(tmp_path):
    f = tmp_path / "subgloss.yml"
    f.write_text("native_language: pt-BR\nlevels: [advanced]\nhints:\n  color: '#FFFF00'\n")
    c = load(f, environ={"SUBGLOSS_LLM__MODEL": "claude-haiku-5-5", "SUBGLOSS_HINTS__MIN_SECONDS": "4",
                         "SUBGLOSS_LEVELS": "rare,full"})
    assert c.native_name == "Portuguese (Brazil)"
    assert c["hints"]["color"] == "#FFFF00" and c["hints"]["min_seconds"] == 4
    assert c["llm"]["model"] == "claude-haiku-5-5"
    assert c.levels == [1, 3]


@pytest.mark.parametrize("yml", ["levels: [easy]\n", "hints: {position: middle}\n",
                                 "llm: {provider: command}\n", "llm: {provider: openai}\n"])
def test_rejects_bad_values(tmp_path, yml):
    f = tmp_path / "subgloss.yml"
    f.write_text(yml)
    with pytest.raises(ConfigError):
        load(f, environ={})


def test_language_names():
    assert language_name("de") == "German"
    assert language_name("zh-TW") == "Chinese (traditional characters)"
    assert language_name("xx-YY") == "xx-YY"


def test_english_only_mode(tmp_path):
    from subgloss.gloss import _context_prompt, _gloss_prompt
    c = load(environ={"SUBGLOSS_DATA_DIR": str(tmp_path), "SUBGLOSS_NATIVE_LANGUAGE": "en-GB"})
    assert c.english and c.native_name == "English (United Kingdom)"
    assert c["hints"]["skip_cognates"] is False
    assert "plain-English" in _gloss_prompt(c.native_name) and "{lang}" not in _gloss_prompt(c.native_name)
    assert "plain-English" in _context_prompt(c.native_name)
    assert "native French (France) speakers" in _gloss_prompt("French (France)")
