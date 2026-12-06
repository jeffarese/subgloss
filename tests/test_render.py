from datetime import timedelta

import srt

from subgloss.analyse import Found
from subgloss.render import compose, hint_cues, plan


class G:
    def __init__(self, d):
        self.d = d

    def get(self, k):
        return self.d.get(k)


def cue(n, a, b, text):
    return srt.Subtitle(n, timedelta(seconds=a), timedelta(seconds=b), text)


H = {"repeat_after_minutes": 20, "max_per_line": 3, "skip_cognates": True, "position": "top",
     "min_seconds": 6, "max_on_screen": 3, "color": "#C8C8C8", "italic": True}
GLOSS = G({"bode": {"l": 1, "g": "augurar"}, "mark my words": {"l": 2, "g": "créeme"},
           "mark": {"l": 3, "g": "marcar"}, "storm": {"l": 3, "g": "tormenta"},
           "decoherence": {"l": 1, "g": "decoherencia"}, "ship": {"l": 0}})


def test_levels_are_cumulative():
    subs = [cue(1, 1, 2, "The storm bodes ill.")]
    found = [[Found("storm", "storm", 1, 2), Found("bodes", "bode", 2, 3)]]
    p = plan(subs, found, GLOSS, [1, 2, 3], H)
    assert [h.key for h in p[1]] == ["bode"]
    assert [h.key for h in p[3]] == ["bode", "storm"]   # hardest first
    assert p[1][0].levels == {1, 2, 3}


def test_repeat_only_after_gap():
    subs = [cue(1, 1, 2, "bodes"), cue(2, 60, 61, "bodes"), cue(3, 1300, 1301, "bodes")]
    found = [[Found("bodes", "bode", 0, 1)]] * 3
    hints = plan(subs, found, GLOSS, [1], H)[1]
    assert [h.cue for h in hints] == [0, 2]   # not again after 1 minute, again after 21


def test_word_inside_expression_gets_no_own_hint():
    subs = [cue(1, 1, 2, "Mark my words")]
    found = [[Found("Mark", "mark", 0, 1), Found("Mark my words", "mark my words", 0, 3)]]
    hints = plan(subs, found, GLOSS, [3], H)[3]
    assert [h.key for h in hints] == ["mark my words"]


def test_cognates_and_level_zero_skipped():
    subs = [cue(1, 1, 2, "decoherence ship")]
    found = [[Found("decoherence", "decoherence", 0, 1), Found("ship", "ship", 1, 2)]]
    assert plan(subs, found, GLOSS, [3], H)[3] == []


def test_context_drop_and_fix():
    subs = [cue(1, 1, 2, "bodes"), cue(2, 3, 4, "Mark my words")]
    found = [[Found("bodes", "bode", 0, 1)], [Found("Mark my words", "mark my words", 0, 3)]]
    ctx = {(1000, "bode"): "", (3000, "mark my words"): "fíjate bien"}
    hints = plan(subs, found, GLOSS, [3], H, ctx)[3]
    assert [(h.key, h.gloss) for h in hints] == [("mark my words", "fíjate bien")]


def test_max_per_line():
    g = G({f"w{i}": {"l": 1, "g": f"g{i}"} for i in range(5)})
    subs = [cue(1, 1, 2, "x")]
    found = [[Found(f"w{i}", f"w{i}", i, i + 1) for i in range(5)]]
    assert len(plan(subs, found, g, [1], H)[1]) == 3


def test_hints_stack_and_hold():
    t = timedelta
    items = [(t(seconds=1), t(seconds=7), "a = 1"), (t(seconds=2), t(seconds=8), "b = 2")]
    assert hint_cues(items, 3) == [(t(seconds=1), t(seconds=2), "a = 1"),
                                   (t(seconds=2), t(seconds=7), "a = 1\nb = 2"),
                                   (t(seconds=7), t(seconds=8), "b = 2")]


def test_compose_top_and_inline():
    subs = [cue(1, 1, 2, "The storm bodes ill.")]
    hints = plan(subs, [[Found("bodes", "bode", 2, 3)]], GLOSS, [1], H)[1]
    top = list(srt.parse(compose(subs, hints, H)))
    assert top[0].content == "The storm bodes ill."
    assert top[1].content == '{\\an8}<font color="#C8C8C8"><i>bodes = augurar</i></font>'
    assert top[1].end - top[1].start == timedelta(seconds=6)    # held, though the line lasts 1 s
    inline = list(srt.parse(compose(subs, hints, {**H, "position": "inline", "italic": False, "color": ""})))
    assert inline == [cue(1, 1, 2, "The storm bodes ill.\nbodes = augurar")]
