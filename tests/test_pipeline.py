"""End to end with real spaCy and the bundled glossary; the model is a stub."""
import srt

from subgloss.llm import Provider
from subgloss.pipeline import Engine, remove_stale
from subgloss.sources import Source


class Stub(Provider):
    name = "stub"

    def __init__(self):
        self.prompts = []

    def complete_json(self, prompt, schema):
        self.prompts.append(prompt)
        if "Items:" in prompt:   # context check: drop "left is", keep the rest
            items = [line.split(".", 1)[0] for line in prompt.split("Items:\n", 1)[1].splitlines() if line]
            return {"items": [{"i": int(i), "v": "drop" if '"left is"' in line else "ok", "g": ""}
                              for i, line in zip(items, prompt.split("Items:\n", 1)[1].splitlines())]}
        words = [line.split("\t")[0] for line in prompt.split("example line):\n", 1)[1].splitlines() if line]
        return {"entries": [{"w": w, "l": 2, "g": f"<{w}>"} for w in words]}


def test_try_srt_end_to_end(cfg, sample_srt, tmp_path, monkeypatch):
    stub = Stub()
    eng = Engine(cfg, provider=stub)
    video = sample_srt.with_name("Storm (2026).mkv")
    video.write_bytes(b"")
    monkeypatch.setattr("subgloss.pipeline.find_source", lambda *a, **k: Source("external", sample_srt))
    res = eng.process([video])[0]
    assert res.status == "ok"
    names = sorted(f.name for f in tmp_path.iterdir() if f.name.endswith(".srt"))
    assert "Storm (2026).en.hints-rare.srt" in names and "Storm (2026).en.hints-full.srt" in names
    rare = (tmp_path / "Storm (2026).en.hints-rare.srt").read_text()
    assert "bodes = augurar" in rare
    full = list(srt.parse((tmp_path / "Storm (2026).en.hints-full.srt").read_text()))
    hints = [s.content for s in full if s.content.startswith("{\\an8}")]
    assert not any("left is" in h for h in hints)          # dropped by the context check
    from subgloss.sources import video_id
    shown = [row for row in eng.state.vocabulary(video_id(video)) if row[1] == "bodes"]
    assert [row[0] for row in shown] == [3000, 1800000]   # first time, and again 30 min later
    assert eng.is_done(video)
    assert eng.todo([tmp_path]) == []


def test_upgrade_removes_old_files(cfg, tmp_path):
    old = tmp_path / "Storm.720p.en.hints-rare.srt"
    old.write_text("x")
    keep = tmp_path / "Storm.en.srt"
    keep.write_text("x")
    new = tmp_path / "Storm.1080p.mkv"
    new.write_bytes(b"")
    remove_stale(new, cfg, set(cfg["file_names"].values()))
    assert not old.exists() and keep.exists()


def test_discover_skips_extras(cfg, tmp_path):
    for rel in ["Movie (2020)/Movie.mkv", "Movie (2020)/Featurettes/Making of.mkv",
                "Movie (2020)/Movie-sample.mkv", "Show/Season 01/Show - S01E01.mkv", "Show/notes.txt"]:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")
    eng = Engine(cfg)
    found = sorted(p.relative_to(tmp_path).as_posix() for p in eng.discover([tmp_path]))
    assert found == ["Movie (2020)/Movie.mkv", "Show/Season 01/Show - S01E01.mkv"]


def test_read_through(tmp_path):
    from subgloss.sources import readable
    media, disk = tmp_path / "media", tmp_path / "disk2" / "media"
    (media / "Movies").mkdir(parents=True)
    (disk / "Movies").mkdir(parents=True)
    (media / "Movies" / "a.mkv").write_bytes(b"")
    (disk / "Movies" / "a.mkv").write_bytes(b"")
    rule = f"{media}={tmp_path}/disk*/media"
    assert readable(media / "Movies" / "a.mkv", [rule]) == disk / "Movies" / "a.mkv"
    assert readable(media / "Movies" / "b.mkv", [rule]) == media / "Movies" / "b.mkv"
