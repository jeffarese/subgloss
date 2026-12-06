"""subgloss command line.

  subgloss init                 write a commented subgloss.yml, asking a few questions
  subgloss try MOVIE.mkv        one video (or .srt): write its files to ./subgloss-preview and show a preview
  subgloss scan [PATH ...]      do every video in the library (or in PATH) that has no files yet
  subgloss serve                scan on a schedule, take Radarr/Sonarr webhooks, status page on :8686
  subgloss rerender [PATH ...]  rewrite finished videos after changing colours, position or levels
  subgloss vocab MOVIE.mkv      the film's vocabulary list (TSV, imports into Anki)
  subgloss status               what has been done
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from . import __version__
from .config import LEVELS, ConfigError, load
from .glossary import available_seeds

DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"
LEVEL_COLOR = {1: "\033[38;5;209m", 2: "\033[38;5;179m", 3: "\033[38;5;110m"}
LEVEL_NAME = {v: k for k, v in LEVELS.items()}


def color_ok() -> bool:
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def c(code: str, text: str) -> str:
    return f"{code}{text}{RESET}" if color_ok() else text


def short(path: Path) -> str:
    """A path relative to the current folder when it is inside it."""
    try:
        return str(Path(path).relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def ts(ms: int) -> str:
    s = ms // 1000
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


# init --------------------------------------------------------------------------------
TEMPLATE = """\
# subgloss settings. Every key is optional; see README.md for the full list.

# Folders with your films and series, as this container sees them.
library:
{library}

# Your native language: the hints are written in it. Any BCP 47 code works
# (es-ES, es-MX, pt-BR, fr-FR, de-DE, it-IT, pl-PL, ja-JP...). "en" gives
# English-only hints: a plain-English explanation instead of a translation.
native_language: {lang}

# Which levels of help to write. Each one becomes its own subtitle track:
#   rare      only the hard stuff: archaic words, slang, jargon     (twixt, bunt gasket, bugger)
#   advanced  + C1 words and idioms                                 (mark my words, bodes ill)
#   full      + B2 words some learners still miss                   (set sail, count on)
levels: [{levels}]

# Track file names: <video>.en.<name>.srt
file_names:
  rare: hints-rare
  advanced: hints-advanced
  full: hints-full

hints:
  position: top          # top: own line at the top of the screen | inline: under the dialogue line
  color: "#C8C8C8"
  italic: true
  min_seconds: 6         # a hint stays at least this long, even if its line is shorter
  repeat_after_minutes: 20

llm:
  provider: {provider}{llm_extra}
  context_check: expressions   # re-check idioms in their line (fixes "hold on", "left is"...)

# Optional: refresh Plex after writing, so new tracks show up without a library scan.
# plex:
#   url: http://plex:32400
#   token: YOUR_PLEX_TOKEN
"""

PROVIDERS = {
    "anthropic": ("Claude (Anthropic API key)", "\n  model: claude-sonnet-5-5"),
    "openai": ("OpenAI-compatible: Ollama, LM Studio, OpenRouter, OpenAI",
               "\n  base_url: http://ollama:11434/v1\n  model: qwen3:14b"),
    "command": ("a command, e.g. the claude CLI", '\n  command: ["claude", "-p", "--output-format", "json"]'),
    "none": ("no model: only words already in the bundled glossary", ""),
}


def ask(q: str, default: str) -> str:
    if not sys.stdin.isatty():
        return default
    a = input(f"{q} {c(DIM, f'[{default}]')} ").strip()
    return a or default


def cmd_init(a) -> int:
    dest = Path(a.path)
    if dest.exists() and not a.force:
        print(f"{dest} exists (use --force to replace it)")
        return 1
    seeds = available_seeds()
    print(c(BOLD, "subgloss setup") + c(DIM, f"  (ready-made glossaries: {', '.join(seeds)})"))
    lang = ask("Your native language (BCP 47 code, or en for English-only hints)?", "es-ES")
    lib = ask("Media folders, comma separated?", "/media/movies,/media/tv")
    print("Levels: rare (fewest hints), advanced, full (most hints)")
    levels = ask("Which levels should get a track?", "rare,advanced,full")
    chosen = [x.strip() for x in levels.split(",") if x.strip() in LEVELS] or list(LEVELS)
    for k, (desc, _) in PROVIDERS.items():
        print(f"  {k:10} {desc}")
    provider = ask("Language model for new words?", "anthropic")
    if provider not in PROVIDERS:
        provider = "anthropic"
    text = TEMPLATE.format(library="\n".join(f"  - {x.strip()}" for x in lib.split(",") if x.strip()),
                           lang=lang, levels=", ".join(chosen), provider=provider,
                           llm_extra=PROVIDERS[provider][1])
    dest.write_text(text)
    print(f"wrote {dest}. Next: subgloss try <a film>")
    if provider == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
        print(c(DIM, "Claude needs credentials: `ant auth login`, or set ANTHROPIC_API_KEY"))
    return 0


# try ---------------------------------------------------------------------------------
def cmd_try(a, cfg) -> int:
    from .analyse import analyse, read_srt
    from .gloss import gloss_missing
    from .llm import NoProvider
    from .pipeline import Engine
    from .sources import find_source, video_id

    eng = Engine(cfg)
    path = Path(os.path.abspath(a.file))
    out_dir = None if a.write else Path(os.path.abspath(a.out))
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    before = len(eng.glossary)
    if path.suffix.lower() == ".srt":
        base = path.name[:-4]
        for tag in (".en", ".eng"):
            if base.lower().endswith(tag):
                base = base[: -len(tag)]
        video, src, kind = path.with_name(base + ".mkv"), path, "srt file"
        out_dir = out_dir or path.parent
    else:
        video = path
        print(c(DIM, "finding the English subtitles (PGS needs OCR: a few minutes)..."))
        s = find_source(video, eng.cache, eng.own_names, cfg["subtitles"], cfg["read_through"])
        if not s.path:
            print(f"no usable English subtitle: {s.detail}")
            return 1
        src, kind = s.path, {"external": "external .srt", "text": "embedded text track", "pgs": "embedded PGS (OCR)",
                             "cached": "cached"}.get(s.kind, s.kind)
    h = cfg["hints"]
    subs = read_srt(src)
    per_cue, examples = analyse(subs, h["rare_threshold"], h["expressions"])
    if not isinstance(eng.provider, NoProvider):
        llm = cfg["llm"]
        gloss_missing(eng.glossary, examples, eng.provider, cfg.native_name, llm["batch_size"], llm["workers"],
                      log=lambda m: print(c(DIM, m)))
    res = eng.render_video(video, src, subs, per_cue, out_dir)
    if not out_dir:
        from . import plex
        plex.refresh_folders(cfg, {video.parent})

    print()
    print(c(BOLD, video.parent.name if path.suffix.lower() != ".srt" else path.name))
    print(c(DIM, f"  source: {kind} · {len(subs):,} lines · glossary {len(eng.glossary):,} entries"
                 f" (+{len(eng.glossary) - before} new)"))
    print()
    for lv, f in zip(sorted(res.counts), res.files):
        print(f"  {c(LEVEL_COLOR[lv], f'{LEVEL_NAME[lv]:9}')} {res.counts[lv]:5} hints   {c(DIM, short(f))}")
    vocab = eng.state.vocabulary(video_id(video))
    if vocab and a.lines > 0:
        print()
        by_line: dict[tuple[int, str], list] = {}
        for start, surface, level, gloss, line in vocab:
            by_line.setdefault((start, line), []).append((surface, level, gloss))
        shown = hinted = 0
        for (start, line), items in by_line.items():
            if shown >= a.lines:
                break
            if a.level and not any(lv == LEVELS[a.level] for _, lv, _ in items):
                continue
            print(f"  {c(DIM, ts(start))}  {line}")
            for surface, level, gloss in items:
                print(f"            {c(LEVEL_COLOR[level], f'{surface} = {gloss}'):<60} "
                      f"{c(DIM, LEVEL_NAME[level])}")
            shown += 1
            hinted += len(items)
        if len(vocab) > hinted:
            print(c(DIM, f"\n  … {len(vocab) - hinted} more. "
                         f"Full list: subgloss vocab \"{a.file}\""))
    return 0


# other commands ------------------------------------------------------------------------
def cmd_scan(a, cfg) -> int:
    from .pipeline import Engine
    results = Engine(cfg).scan(a.paths or None, retry=a.retry, limit=a.limit)
    ok = sum(r.status == "ok" for r in results)
    print(f"done: {ok} with hints, {len(results) - ok} without")
    return 0


def cmd_rerender(a, cfg) -> int:
    from .pipeline import Engine
    print(f"rewrote {Engine(cfg).rerender(a.paths or None)} video(s)")
    return 0


def cmd_vocab(a, cfg) -> int:
    from .pipeline import Engine
    from .sources import video_id
    rows = Engine(cfg).state.vocabulary(video_id(Path(os.path.abspath(a.file))))
    if not rows:
        print("no hints recorded for that file (run try or scan first)", file=sys.stderr)
        return 1
    top = LEVELS[a.level] if a.level else 3
    seen = set()
    print("english\tgloss\tlevel\texample\ttime")
    for start, surface, level, gloss, line in rows:
        if level > top or surface in seen:
            continue
        seen.add(surface)
        print(f"{surface}\t{gloss}\t{LEVEL_NAME[level]}\t{line}\t{ts(start)}")
    return 0


def cmd_status(a, cfg) -> int:
    from .pipeline import Engine
    eng = Engine(cfg)
    s = eng.state.summary()
    print(f"{cfg.native_name} · levels {', '.join(cfg['levels'])} · glossary {len(eng.glossary):,}"
          f" · {s['hints']:,} hints written")
    for k, v in sorted(s["videos"].items()):
        print(f"  {k:7} {v}")
    return 0


def cmd_serve(a, cfg) -> int:
    from .server import serve
    serve(cfg)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="subgloss", description="Native-language hints for hard English "
                                 "words, as extra subtitle tracks for Plex, Jellyfin and Emby.")
    ap.add_argument("--config", help="settings file (default: ./subgloss.yml or /config/subgloss.yml)")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--version", action="version", version=f"subgloss {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init", help="write a subgloss.yml")
    p.add_argument("--path", default="subgloss.yml")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("try", help="one video or .srt, with a preview")
    p.add_argument("file")
    p.add_argument("--out", default="subgloss-preview", help="folder for the files (default ./subgloss-preview)")
    p.add_argument("--write", action="store_true", help="write next to the video, like scan does")
    p.add_argument("--lines", type=int, default=12, help="lines to preview")
    p.add_argument("--level", choices=list(LEVELS), help="preview only lines with hints of this level")
    p = sub.add_parser("scan", help="do every video without files")
    p.add_argument("paths", nargs="*")
    p.add_argument("--retry", action="store_true", help="also retry videos that had no subtitle or failed")
    p.add_argument("--limit", type=int)
    sub.add_parser("serve", help="schedule + webhooks + status page")
    p = sub.add_parser("rerender", help="rewrite finished videos with the current settings")
    p.add_argument("paths", nargs="*")
    p = sub.add_parser("vocab", help="a video's vocabulary list as TSV")
    p.add_argument("file")
    p.add_argument("--level", choices=list(LEVELS))
    sub.add_parser("status", help="counts")
    a = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    for noisy in ("httpx", "httpx2", "anthropic", "pgsrip", "cleanit", "trakit"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    if a.cmd == "init":
        return cmd_init(a)
    try:
        cfg = load(a.config)
    except ConfigError as e:
        print(f"config: {e}", file=sys.stderr)
        return 2
    from .llm import LLMError
    try:
        return {"try": cmd_try, "scan": cmd_scan, "serve": cmd_serve, "rerender": cmd_rerender,
                "vocab": cmd_vocab, "status": cmd_status}[a.cmd](a, cfg)
    except LLMError as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
