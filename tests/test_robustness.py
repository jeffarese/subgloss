"""Failure paths: what happens when files change, the model misbehaves or settings are odd."""
import os
import stat

import pytest
from conftest import SAMPLE_SRT

from subgloss.analyse import read_srt
from subgloss.config import ConfigError, load
from subgloss.gloss import gloss_missing
from subgloss.glossary import Glossary
from subgloss.llm import LLMError, Provider
from subgloss.pipeline import Engine, write
from subgloss.server import webhook_paths
from subgloss.sources import Source, cache_path, external_srt


# sources -------------------------------------------------------------------------
def test_cache_entry_follows_the_video(tmp_path):
    video = tmp_path / "Storm.mkv"
    video.write_bytes(b"one")
    before = cache_path(tmp_path / "cache", video)
    os.utime(video, ns=(1, 10**18))
    assert cache_path(tmp_path / "cache", video) != before   # replaced file: new cache entry


def test_own_tracks_are_never_a_source(tmp_path):
    video = tmp_path / "Storm.mkv"
    video.write_bytes(b"")
    hint = "1\n00:00:01,000 --> 00:00:02,000\n{\\an8}<font color=\"#C8C8C8\"><i>bodes = augura</i></font>\n"
    (tmp_path / "Storm.en.mytrack.srt").write_text(hint)        # renamed track, found by content
    (tmp_path / "Storm.en.oldname.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nhi\n")
    assert external_srt(video, {"oldname"}) is None
    real = tmp_path / "Storm.en.srt"
    real.write_text("1\n00:00:01,000 --> 00:00:02,000\nhi\n")
    assert external_srt(video, {"oldname"}) == real


def test_utf16_subtitles(tmp_path):
    f = tmp_path / "a.srt"
    f.write_bytes(SAMPLE_SRT.encode("utf-16"))
    assert read_srt(f)[1].content == "The storm bodes ill for us."


# glossing --------------------------------------------------------------------------
class Lazy(Provider):
    """Answers only the first word it is asked about."""

    def __init__(self):
        self.calls = 0

    def complete_json(self, prompt, schema):
        self.calls += 1
        first = prompt.split("example line):\n", 1)[1].splitlines()[0].split("\t")[0]
        return {"entries": [{"w": first.upper(), "l": 1, "g": "x"}]}   # case differs on purpose


def test_omitted_words_are_asked_again_then_parked(tmp_path):
    g = Glossary(tmp_path / "g.json", "xx")
    p = Lazy()
    failed = gloss_missing(g, {"bodes": "it bodes ill", "lads": "lads!", "aye": "aye"}, p, "X", log=lambda m: None)
    assert failed == set()
    assert g.get("aye") == {"l": 1, "g": "x"}                    # answered (matched despite case)
    assert g.get("bodes") == {"l": 1, "g": "x"}                  # answered on the second ask
    assert g.get("lads") == {"l": 0, "omitted": True}            # never answered: parked, not asked forever
    assert p.calls == 2


class Broken(Provider):
    def complete_json(self, prompt, schema):
        raise LLMError("overloaded")


def test_failed_batch_reports_its_words(tmp_path):
    g = Glossary(tmp_path / "g.json", "xx")
    failed = gloss_missing(g, {"bodes": "x", "lads": "y"}, Broken(), "X", log=lambda m: None)
    assert failed == {"bodes", "lads"} and "bodes" not in g


def test_glossary_saves_merge(tmp_path):
    a, b = Glossary(tmp_path / "g.json", "xx"), Glossary(tmp_path / "g.json", "xx")
    a.update({"bodes": {"l": 1, "g": "augura"}})
    b.update({"lads": {"l": 2, "g": "chicos"}})
    assert set(Glossary(tmp_path / "g.json", "xx").entries) == {"bodes", "lads"}


def test_corrupt_glossary_is_set_aside(tmp_path):
    (tmp_path / "g.json").write_text('{"bodes": ')
    g = Glossary(tmp_path / "g.json", "es-ES")
    assert len(g) > 1000                                         # seed loaded again
    assert any(f.name.startswith("g.json.corrupt-") for f in tmp_path.iterdir())


# pipeline ----------------------------------------------------------------------------
def test_partial_then_ok(cfg, sample_srt, tmp_path, monkeypatch):
    video = sample_srt.with_name("Storm (2026).mkv")
    video.write_bytes(b"")
    monkeypatch.setattr("subgloss.pipeline.find_source", lambda *a, **k: Source("external", sample_srt))
    eng = Engine(cfg, provider=Broken())
    eng.glossary.entries.pop("lad", None)                        # a word the seed would have known
    res = eng.process([video])[0]
    assert res.status == "partial" and eng.is_done(video)
    assert eng.todo([tmp_path]) == []                            # not re-asked at once
    assert eng.todo([tmp_path], retry=True) == [video]

    class Fine(Provider):
        def complete_json(self, prompt, schema):
            if "Items:" in prompt:
                return {"items": []}
            words = [ln.split("\t")[0] for ln in prompt.split("example line):\n", 1)[1].splitlines() if ln]
            return {"entries": [{"w": w, "l": 2, "g": "g"} for w in words]}

    eng.provider = Fine()
    assert eng.process([video])[0].status == "ok"


def test_replaced_video_is_done_again(cfg, sample_srt, tmp_path, monkeypatch):
    video = sample_srt.with_name("Storm (2026).mkv")
    video.write_bytes(b"")
    monkeypatch.setattr("subgloss.pipeline.find_source", lambda *a, **k: Source("external", sample_srt))
    eng = Engine(cfg)
    eng.process([video])
    assert eng.is_done(video)
    later = os.stat(video).st_mtime + 60
    os.utime(video, (later, later))                              # an upgrade under the same name
    assert not eng.is_done(video) and eng.todo([tmp_path]) == [video]


def test_unreadable_source_fails_cleanly(cfg, tmp_path, monkeypatch):
    video = tmp_path / "Bad.mkv"
    video.write_bytes(b"")
    junk = tmp_path / "cache.srt"
    junk.write_bytes(b"\x00\x01 not a subtitle")
    monkeypatch.setattr("subgloss.pipeline.find_source", lambda *a, **k: Source("text", junk))
    res = Engine(cfg).process([video])[0]
    assert res.status == "failed" and not junk.exists()


def test_old_track_names_stay_ours(cfg, tmp_path):
    Engine(cfg)                                                  # remembers hints-rare & co.
    cfg.data["file_names"]["rare"] = "easy"
    eng = Engine(cfg)
    assert {"hints-rare", "easy"} <= eng.own_names


@pytest.mark.parametrize("mode", [0o640, "0640", "640"])
def test_file_mode(tmp_path, mode):
    dest = tmp_path / "x.srt"
    write(dest, "x", mode)
    assert stat.S_IMODE(dest.stat().st_mode) == 0o640


# config and webhooks ------------------------------------------------------------------
def test_blank_values_keep_defaults(tmp_path):
    f = tmp_path / "subgloss.yml"
    f.write_text("llm:\n  api_key:\n  command: claude -p --output-format json\n")
    c = load(f, environ={})
    assert c.api_key() is None
    assert c["llm"]["command"] == ["claude", "-p", "--output-format", "json"]


@pytest.mark.parametrize("yml", ["file_names: {rare: sdh}\n", "file_names: {rare: a, advanced: a}\n",
                                 "file_names: {full: 'my track'}\n", "hints: 3\n", "library: 3\n"])
def test_rejects_bad_structure(tmp_path, yml):
    f = tmp_path / "subgloss.yml"
    f.write_text(yml)
    with pytest.raises(ConfigError):
        load(f, environ={})


def test_bad_number_in_env(tmp_path):
    with pytest.raises(ConfigError, match="SUBGLOSS_HINTS__MIN_SECONDS"):
        load(environ={"SUBGLOSS_DATA_DIR": str(tmp_path), "SUBGLOSS_HINTS__MIN_SECONDS": "six"})


@pytest.mark.parametrize("payload", [{"eventType": "Grab", "movie": {"folderPath": "/m/A"}},
                                     {"eventType": "MovieFileDelete", "movie": {"folderPath": "/m/A"}},
                                     ["not", "a", "dict"]])
def test_webhook_ignores_other_events(payload):
    assert webhook_paths(payload, {}) == []
