import sys
from types import SimpleNamespace

import pytest

from subgloss.gloss import _gloss_batch, check_context
from subgloss.llm import (
    AnthropicProvider,
    CommandProvider,
    LLMError,
    Truncated,
    parse_json,
)


def test_parse_json_lenient():
    assert parse_json('Sure!\n```json\n{"entries": []}\n```') == {"entries": []}
    assert parse_json("[1, 2]") == [1, 2]
    with pytest.raises(LLMError):
        parse_json("no json here")


def test_command_provider_unwraps_claude_cli(tmp_path):
    script = tmp_path / "fake.py"
    script.write_text('import json,sys; sys.stdin.read(); '
                      'print(json.dumps({"type":"result","result":"{\\"entries\\": [{\\"w\\":\\"bode\\",\\"l\\":1,\\"g\\":\\"augurar\\"}]}"}))')
    p = CommandProvider([sys.executable, str(script)])
    assert _gloss_batch(p, "Spanish", [("bode", "it bodes ill")]) == {"bode": {"l": 1, "g": "augurar"}}


def test_command_provider_missing_binary():
    with pytest.raises(LLMError) as e:
        CommandProvider(["/nonexistent/llm"]).complete_json("x", {})
    assert e.value.fatal


class FakeMessages:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def create(self, **kw):
        self.calls.append(kw)
        stop, text = self.replies.pop(0)
        return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)])


def anthropic_with(replies):
    p = AnthropicProvider("claude-sonnet-5-5", "medium", api_key="test")
    fake = FakeMessages(replies)
    p.client = SimpleNamespace(beta=SimpleNamespace(messages=fake))
    return p, fake


def test_anthropic_request_shape():
    p, fake = anthropic_with([("end_turn", '{"entries": [{"w": "bode", "l": 1, "g": "augurar"}]}')])
    assert _gloss_batch(p, "Spanish", [("bode", "it bodes ill")])["bode"]["g"] == "augurar"
    kw = fake.calls[0]
    assert kw["model"] == "claude-sonnet-5-5" and kw["fallbacks"] == "default"
    assert kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert kw["output_config"]["effort"] == "medium"
    assert kw["output_config"]["format"]["type"] == "json_schema"


def test_truncated_batch_is_split():
    p, fake = anthropic_with([
        ("max_tokens", ""),
        ("end_turn", '{"entries": [{"w": "a", "l": 1, "g": "x"}]}'),
        ("end_turn", '{"entries": [{"w": "b", "l": 0, "g": ""}]}'),
    ])
    assert _gloss_batch(p, "Spanish", [("a", "."), ("b", ".")]) == {"a": {"l": 1, "g": "x"}, "b": {"l": 0}}
    assert len(fake.calls) == 3


def test_refusal_is_an_error():
    p, _ = anthropic_with([("refusal", "")])
    with pytest.raises(LLMError):
        p.complete_json("x", {})


def test_context_verdicts():
    reply = ('{"items": [{"i": 0, "v": "ok", "g": ""}, {"i": 1, "v": "drop", "g": ""},'
             ' {"i": 2, "v": "fix", "g": "sacar"}, {"i": 9, "v": "ok", "g": ""}]}')
    p, _ = anthropic_with([("end_turn", reply)])
    items = [{"i": i, "surface": "s", "prev": "", "line": "l", "gloss": f"g{i}"} for i in range(3)]
    assert check_context(items, p, "Spanish", log=lambda m: None) == {0: "g0", 1: "", 2: "sacar"}


def test_truncated_single_word_raises():
    p, _ = anthropic_with([("max_tokens", "")])
    with pytest.raises(Truncated):
        _gloss_batch(p, "Spanish", [("a", ".")])
