"""The library run: discover videos, get their English subtitles, gloss new words,
check expressions in context, and write one subtitle file per selected level next
to each video."""
from __future__ import annotations

import concurrent.futures as cf
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from . import plex
from .analyse import analyse, clean, read_srt
from .config import Config
from .gloss import check_context, gloss_missing
from .glossary import Glossary
from .llm import LLMError, NoProvider, Provider, make_provider
from .render import compose, output_path, plan, video_stem
from .sources import VIDEO_EXT, Source, cache_path, external_srt, find_source, video_id
from .state import State

log = logging.getLogger("subgloss")

EXTRAS_DIRS = {"extras", "featurettes", "behind the scenes", "deleted scenes", "interviews",
               "scenes", "shorts", "trailers", "other", "sample", "samples", "@eadir", ".grab"}


@dataclass
class Result:
    video: Path
    status: str                  # ok | partial | none | failed
    kind: str = ""
    detail: str = ""
    counts: dict[int, int] = field(default_factory=dict)
    files: list[Path] = field(default_factory=list)


class Engine:
    def __init__(self, cfg: Config, provider: Provider | None = None):
        self.cfg = cfg
        self.glossary = Glossary(cfg.data_dir / "glossary" / f"{cfg.native}.json", cfg.native)
        self.state = State(cfg.data_dir / "subgloss.db")
        self.provider = provider if provider is not None else make_provider(cfg)
        self.cache = cfg.data_dir / "sources"
        current = set(cfg["file_names"].values())
        self.state.remember_names(current)
        self.own_names = current | self.state.known_names()   # names used before are ours too

    # discovery -----------------------------------------------------------------
    def discover(self, roots: list[str | Path] | None = None) -> list[Path]:
        out = []
        for root in roots or self.cfg["library"]:
            root = Path(os.path.abspath(root))
            if root.is_file():
                out.append(root)
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = sorted(d for d in dirnames
                                     if not d.startswith(".") and d.lower() not in EXTRAS_DIRS)
                for f in sorted(filenames):
                    p = Path(dirpath) / f
                    low = f.lower()
                    if (p.suffix.lower() in VIDEO_EXT and not f.startswith(".")
                            and not any(t in low for t in ("-sample.", ".sample.", "-trailer."))):
                        out.append(p)
        return out

    def is_done(self, video: Path) -> bool:
        """Every selected track exists and is newer than the video: a file replaced
        under the same name (an upgrade) is done again."""
        try:
            changed = video.stat().st_mtime
        except OSError:
            return False
        for lv in self.cfg.levels:
            f = output_path(video, self.cfg.file_name(lv))
            try:
                if f.stat().st_mtime < changed:
                    return False
            except OSError:
                return False
        return True

    def todo(self, roots=None, retry: bool = False) -> list[Path]:
        videos = []
        for v in self.discover(roots):
            row = self.state.video(video_id(v))
            done = self.is_done(v)
            status = row["status"] if row and row["path"] == str(v) else None
            if done and status != "partial":
                continue
            if not retry:
                if status == "none":
                    continue          # no English subtitle: only --retry looks again
                if status in ("failed", "partial") and self.state.age_hours(row) < 24:
                    continue          # model or extraction trouble: tried again once a day
            videos.append(v)
        return videos

    # one group of videos ---------------------------------------------------------
    def _sources(self, videos: list[Path]) -> list[Source]:
        workers = max(1, self.cfg["subtitles"]["extract_workers"])
        with cf.ThreadPoolExecutor(workers) as pool:
            return list(pool.map(lambda v: find_source(v, self.cache, self.own_names, self.cfg["subtitles"],
                                                       self.cfg["read_through"]), videos))

    def _context(self, vid: str, subs, per_cue) -> dict[tuple[int, str], str]:
        ctx = self.state.context(vid)
        if self.cfg["llm"]["context_check"] == "off" or isinstance(self.provider, NoProvider):
            return ctx
        texts = [clean(s.content).strip() for s in subs]
        for _ in range(3):   # a dropped hint can let a later one of the same key show: check those too
            plans = plan(subs, per_cue, self.glossary, self.cfg.levels, self.cfg["hints"], ctx)
            pending = {}
            for hints in plans.values():
                for h in hints:
                    if h.is_expression and (h.start_ms, h.key) not in ctx:
                        pending[(h.start_ms, h.key)] = h
            if not pending:
                break
            hs = list(pending.values())
            items = [{"i": n, "surface": h.surface, "prev": texts[h.cue - 1] if h.cue else "",
                      "line": texts[h.cue], "gloss": h.gloss} for n, h in enumerate(hs)]
            verdicts = check_context(items, self.provider, self.cfg.native_name, log=log.info)
            new = {(hs[i].start_ms, hs[i].key): g for i, g in verdicts.items()}
            if not new:
                break
            self.state.save_context(vid, new)
            ctx.update(new)
        return ctx

    def render_video(self, video: Path, src: Path, subs=None, per_cue=None, out_dir: Path | None = None,
                     use_llm: bool = True) -> Result:
        h = self.cfg["hints"]
        if subs is None:
            subs = read_srt(src)
            per_cue, _ = analyse(subs, h["rare_threshold"], h["expressions"])
        vid = video_id(video)
        ctx = self._context(vid, subs, per_cue) if use_llm else self.state.context(vid)
        plans = plan(subs, per_cue, self.glossary, self.cfg.levels, h, ctx)
        res = Result(video, "ok")
        for lv, hints in plans.items():
            dest = output_path(video, self.cfg.file_name(lv))
            if out_dir:
                dest = Path(out_dir) / dest.name
            write(dest, compose(subs, hints, h), self.cfg["file_mode"])
            res.files.append(dest)
            res.counts[lv] = len(hints)
        if not out_dir:
            remove_stale(video, self.cfg, self.own_names)
        texts = [clean(s.content).strip() for s in subs]
        rows, seen = [], set()
        for hints in plans.values():
            for x in hints:
                if (x.start_ms, x.key) not in seen:
                    seen.add((x.start_ms, x.key))
                    rows.append((x.start_ms, x.key, x.surface, x.level, "".join(map(str, sorted(x.levels))),
                                 texts[x.cue], texts[x.cue - 1] if x.cue else "", x.gloss))
        self.state.save_hints(vid, rows)
        return res

    def process(self, videos: list[Path], out_dir: Path | None = None) -> list[Result]:
        sources = self._sources(videos)
        h = self.cfg["hints"]
        ready, results, examples = [], [], {}
        failed_keys: set[str] = set()
        for video, src in zip(videos, sources):
            if not src.path:
                status = "none" if src.kind == "none" else "failed"
                self.state.set_video(video_id(video), str(video), status, src.kind, src.detail)
                log.info(f"{status:7} {display(video)}: {src.detail}")
                results.append(Result(video, status, src.kind, src.detail))
                continue
            try:
                subs = read_srt(src.path)
                per_cue, ex = analyse(subs, h["rare_threshold"], h["expressions"])
            except Exception as e:
                src.path.unlink(missing_ok=True)     # don't keep a cache entry that cannot be read
                detail = f"unreadable subtitles: {e}"
                self.state.set_video(video_id(video), str(video), "failed", src.kind, detail)
                log.info(f"failed  {display(video)}: {detail}")
                results.append(Result(video, "failed", src.kind, detail))
                continue
            for k, v in ex.items():
                examples.setdefault(k, v)
            ready.append((video, src, subs, per_cue, set(ex)))
        if ready and not isinstance(self.provider, NoProvider):
            llm = self.cfg["llm"]
            failed_keys = gloss_missing(self.glossary, examples, self.provider, self.cfg.native_name,
                                        llm["batch_size"], llm["workers"], log=log.info)
        for video, src, subs, per_cue, keys in ready:
            try:
                res = self.render_video(video, src.path, subs, per_cue, out_dir)
                if keys & failed_keys:
                    res.status, res.detail = "partial", "some words could not be glossed; redone next scan"
            except LLMError as e:
                if e.fatal:
                    raise
                res = Result(video, "failed", src.kind, str(e))
            except OSError as e:
                res = Result(video, "failed", src.kind, f"cannot write: {e}")
            except Exception as e:
                log.exception(f"failed  {display(video)}")
                res = Result(video, "failed", src.kind, f"{type(e).__name__}: {e}")
            res.kind = src.kind
            counts = "/".join(str(res.counts[lv]) for lv in sorted(res.counts))
            self.state.set_video(video_id(video), str(video), res.status, src.kind, res.detail, counts)
            names = "/".join(self.cfg["levels"])
            log.info(f"{res.status:7} {display(video)}" + (f": {counts} hints ({names})" if counts else "")
                     + (f" ({res.detail})" if res.detail else ""))
            results.append(res)
        if not out_dir:
            plex.refresh_folders(self.cfg, {r.video.parent for r in results if r.status in ("ok", "partial")})
        return results

    def scan(self, roots=None, retry: bool = False, limit: int | None = None) -> list[Result]:
        videos = self.todo(roots, retry)
        if limit:
            videos = videos[:limit]
        log.info(f"{len(videos)} video(s) to do; glossary has {len(self.glossary):,} entries")
        group = max(1, self.cfg["schedule"]["group_size"])
        results = []
        for i in range(0, len(videos), group):
            results += self.process(videos[i:i + group])
        return results

    def rerender(self, roots=None) -> int:
        """Rewrite every finished video's files from cached subtitles (after changing
        colours, position or levels). No extraction, no OCR, no model calls."""
        n = 0
        for video in self.discover(roots):
            row = self.state.video(video_id(video))
            if not row or row["status"] not in ("ok", "partial"):
                continue
            try:
                src = cache_path(self.cache, video, external_srt(video, self.own_names,
                                                                 self.cfg["subtitles"]["prefer_sdh"]))
                if not src.exists():
                    continue          # the video changed since: the next scan redoes it
                self.render_video(video, src, use_llm=False)
                n += 1
            except Exception as e:
                log.warning(f"rerender failed for {display(video)}: {type(e).__name__}: {e}")
        return n


def display(video: Path) -> str:
    parent = video.parent.name
    return f"{parent}/{video.name}" if parent.lower().startswith("season") else (parent or video.name)


def write(dest: Path, text: str, mode: str) -> None:
    tmp = dest.with_name(f".{dest.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        # YAML reads an unquoted 0664 as the number 436 (= 0o664); a quoted "0664" is octal text
        os.chmod(tmp, mode if isinstance(mode, int) else int(str(mode), 8))
    except (OSError, ValueError):
        pass
    tmp.replace(dest)


def remove_stale(video: Path, cfg: Config, own_names: set[str]) -> None:
    """Our files left from a previous file name of this video (a Radarr/Sonarr upgrade
    renames it), and files of levels no longer selected."""
    folder = video.parent
    stems = {video_stem(v) for v in folder.iterdir() if v.suffix.lower() in VIDEO_EXT}
    keep = {cfg.file_name(lv) for lv in cfg.levels}
    me = video_stem(video)
    for f in folder.iterdir():
        for name in own_names:
            suffix = f".en.{name}.srt"
            if f.name.endswith(suffix):
                stem = f.name[: -len(suffix)]
                if stem not in stems or (stem == me and name not in keep):
                    f.unlink(missing_ok=True)
