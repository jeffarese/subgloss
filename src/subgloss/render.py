"""Decide which hints each level shows, and write the subtitle files.

A key is shown at its first appearance and again only after `repeat_after_minutes`;
at most `max_per_line` per cue, hardest first, expressions before single words, and
a word inside a hinted expression gets no hint of its own.

position: top (default) puts hints on their own line at the top of the screen
({\\an8}), held at least `min_seconds` so a fast line cannot take them away, stacked
oldest first. position: inline appends them under the dialogue line instead, for
players that ignore positioning.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import srt

from .analyse import Found
from .glossary import is_cognate


@dataclass
class Hint:
    cue: int            # index into the cue list
    start_ms: int
    key: str
    surface: str
    level: int
    gloss: str
    levels: set[int] = field(default_factory=set)   # selected levels whose file shows it

    @property
    def is_expression(self) -> bool:
        return " " in self.key

    @property
    def text(self) -> str:
        return f"{self.surface} = {self.gloss}"


def ms(t: timedelta) -> int:
    return int(t.total_seconds() * 1000)


def plan(subs: list[srt.Subtitle], per_cue: list[list[Found]], glossary, levels: list[int],
         hints_cfg: dict, ctx: dict[tuple[int, str], str] | None = None) -> dict[int, list[Hint]]:
    """level -> hints its file shows, in order. ctx maps (start_ms, key) to a gloss
    checked in context; "" there means the hint is dropped at that spot."""
    ctx = ctx or {}
    repeat = timedelta(minutes=hints_cfg["repeat_after_minutes"])
    out: dict[int, list[Hint]] = {}
    shared: dict[tuple[int, str], Hint] = {}
    for top in levels:
        last_shown: dict[str, timedelta] = {}
        shown: list[Hint] = []
        for n, (sub, found) in enumerate(zip(subs, per_cue)):
            start = ms(sub.start)
            cands, seen = [], set()
            for f in found:
                e = glossary.get(f.key)
                if not e or not e.get("g") or not 1 <= e.get("l", 0) <= top or f.key in seen:
                    continue
                if hints_cfg["skip_cognates"] and not f.is_expression and is_cognate(f.key, e["g"]):
                    continue
                gloss = ctx.get((start, f.key), e["g"])
                if not gloss:
                    continue      # checked in context: literal use here
                seen.add(f.key)
                prev = last_shown.get(f.key)
                if prev is not None and sub.start - prev < repeat:
                    continue
                cands.append((e["l"], not f.is_expression, f, gloss))
            cands.sort(key=lambda c: (c[0], c[1]))
            covered: set[int] = set()
            picked = []
            for lv, _, f, gloss in cands:
                span = set(range(f.start, f.end))
                if span & covered:
                    continue      # a word inside an expression already hinted
                covered |= span
                picked.append((lv, f, gloss))
            for lv, f, gloss in picked[:hints_cfg["max_per_line"]]:
                last_shown[f.key] = sub.start
                h = shared.setdefault((start, f.key), Hint(n, start, f.key, f.surface.lower(), lv, gloss))
                h.levels.add(top)
                shown.append(h)
        out[top] = shown
    return out


def hint_cues(items: list[tuple[timedelta, timedelta, str]], max_on_screen: int):
    """Non-overlapping top-of-screen cues showing every hint alive at each moment,
    oldest first, at most max_on_screen lines."""
    points = sorted({t for a, b, _ in items for t in (a, b)})
    cues: list[tuple[timedelta, timedelta, str]] = []
    for a, b in zip(points, points[1:]):
        live = [x for x in items if x[0] <= a and x[1] >= b][-max_on_screen:]
        if not live:
            continue
        text = "\n".join(t for _, _, t in live)
        if cues and cues[-1][2] == text and cues[-1][1] == a:
            cues[-1] = (cues[-1][0], b, text)
        else:
            cues.append((a, b, text))
    return cues


def style(text: str, hints_cfg: dict) -> str:
    if hints_cfg["italic"]:
        text = f"<i>{text}</i>"
    if hints_cfg["color"]:
        text = f'<font color="{hints_cfg["color"]}">{text}</font>'
    return text


def compose(subs: list[srt.Subtitle], hints: list[Hint], hints_cfg: dict) -> str:
    """The SubRip text of one level's file: the original dialogue plus the hints."""
    if hints_cfg["position"] == "inline":
        extra: dict[int, list[str]] = {}
        for h in hints:
            extra.setdefault(h.cue, []).append(style(h.text, hints_cfg))
        out = [srt.Subtitle(0, s.start, s.end, "\n".join([s.content, *extra.get(n, [])]))
               for n, s in enumerate(subs)]
        return srt.compose(out, reindex=True)
    hold = timedelta(seconds=hints_cfg["min_seconds"])
    items = [(subs[h.cue].start, max(subs[h.cue].end, subs[h.cue].start + hold), h.text) for h in hints]
    out = [srt.Subtitle(0, s.start, s.end, s.content) for s in subs]
    for a, b, text in hint_cues(items, hints_cfg["max_on_screen"]):
        body = "\n".join(style(t, hints_cfg) for t in text.split("\n"))
        out.append(srt.Subtitle(0, a, b, "{\\an8}" + body))
    out.sort(key=lambda x: (x.start, x.end))
    return srt.compose(out, reindex=True)


def video_stem(video: Path) -> str:
    return video.name[: -len(video.suffix)] if video.suffix else video.name


def output_path(video: Path, name: str) -> Path:
    """Movie.mkv -> Movie.en.<name>.srt: Plex, Jellyfin and Emby list it as an English track."""
    return video.with_name(f"{video_stem(video)}.en.{name}.srt")
