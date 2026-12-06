"""Find the English dialogue of a video, as SubRip text.

In order of preference: an English .srt next to the video, an embedded text track
(ffmpeg), or an embedded image track (PGS, the usual case for Blu-ray remuxes),
extracted and read with OCR (pgsrip + tesseract). Forced and commentary tracks are
skipped; non-SDH is preferred unless subtitles.prefer_sdh is set.

The result is cached under <data_dir>/sources/<id>-<fingerprint>.en.srt. The
fingerprint covers the size and modification time of the video (and of the external
.srt), so a replaced file, even under the same name, is read again.
"""
from __future__ import annotations

import glob
import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

VIDEO_EXT = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".m2ts", ".wmv", ".webm", ".mpg", ".mpeg"}
TEXT_CODECS = {"subrip", "ass", "ssa", "mov_text", "webvtt", "text"}
IMAGE_CODECS = {"hdmv_pgs_subtitle"}
ENGLISH = {"en", "eng", "english"}
# a cue written by subgloss in the top position: "{\an8}<font ...><i>word = gloss</i>"
HINT_CUE = re.compile(r"\{\\an8\}(?:<font[^>]*>)?(?:<i>)?[^\n<]+ = ")


@dataclass
class Source:
    kind: str            # external | text | pgs | cached | none | failed
    path: Path | None    # cached .srt, when found
    detail: str = ""


def video_id(video: Path) -> str:
    return hashlib.sha1(str(video).encode()).hexdigest()[:12]


def fingerprint(*paths: Path) -> str:
    h = hashlib.sha1()
    for p in paths:
        st = Path(p).stat()
        h.update(f"{st.st_size}:{st.st_mtime_ns};".encode())
    return h.hexdigest()[:8]


def cache_path(cache: Path, video: Path, ext: Path | None = None) -> Path:
    return cache / f"{video_id(video)}-{fingerprint(video, *([ext] if ext else []))}.en.srt"


def readable(video: Path, read_through: list) -> Path:
    """The same file through a faster path, if one is configured, e.g. on Unraid
    {"from": "/media", "to": "/mnt/disk*/media"} reads the array disk directly
    instead of going through the shfs user share. A rule may also be the string
    "/media=/mnt/disk*/media" (handy in an environment variable)."""
    for rule in read_through or []:
        if isinstance(rule, str):
            src, _, dst = rule.partition("=")
            rule = {"from": src.strip(), "to": dst.strip()}
        base = rule.get("from", "")
        if base and str(video).startswith(base.rstrip("/") + "/"):
            rel = Path(video).relative_to(base)
            for d in sorted(glob.glob(rule.get("to", ""))):
                f = Path(d) / rel
                if f.exists():
                    return f
    return video


def is_hint_file(f: Path) -> bool:
    """A file subgloss wrote (top position), whatever it is called."""
    try:
        with open(f, "rb") as fh:
            head = fh.read(200_000).decode("utf-8", errors="replace")
    except OSError:
        return False
    return bool(HINT_CUE.search(head))


def external_srt(video: Path, own_names: set[str], prefer_sdh: bool = False) -> Path | None:
    stem = video.name[: -len(video.suffix)]
    best = None
    for f in video.parent.iterdir():
        n = f.name
        if not n.startswith(stem + ".") or not n.lower().endswith(".srt"):
            continue
        tags = n[len(stem):].lower().split(".")[1:-1]
        if not tags or tags[0] not in ENGLISH or "forced" in tags:
            continue
        if any(t in own_names for t in tags) or is_hint_file(f):
            continue      # one of our own files
        sdh = any(t in ("hi", "sdh", "cc") for t in tags)
        rank = int(sdh != prefer_sdh)
        if best is None or rank < best[0]:
            best = (rank, f)
    return best and best[1]


def probe(video: Path) -> list[dict]:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "s", "-show_entries",
         "stream=index,codec_name:stream_tags=language,title:stream_disposition=forced,hearing_impaired",
         "-of", "json", str(video)], capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(f"ffprobe: {r.stderr.strip()[-200:]}")
    return json.loads(r.stdout or "{}").get("streams", [])


def pick_stream(streams: list[dict], prefer_sdh: bool = False, ocr: bool = True) -> tuple[int, str] | None:
    """(stream index, "text" | "pgs") of the best English dialogue track."""
    best = None
    for s in streams:
        tags = {k.lower(): v for k, v in s.get("tags", {}).items()}
        if tags.get("language", "").lower() not in ENGLISH:
            continue
        title = tags.get("title", "").lower()
        disp = s.get("disposition", {})
        if disp.get("forced") or "forced" in title or "commentary" in title:
            continue
        codec = s.get("codec_name")
        kind = "text" if codec in TEXT_CODECS else "pgs" if codec in IMAGE_CODECS and ocr else None
        if not kind:
            continue
        sdh = bool(disp.get("hearing_impaired")) or bool(re.search(r"sdh|hearing|\bcc\b", title))
        rank = (0 if kind == "text" else 1, int(sdh != prefer_sdh))
        if best is None or rank < best[0]:
            best = (rank, s["index"], kind)
    return best and (best[1], best[2])


def extract(video: Path, index: int, kind: str, dest: Path) -> None:
    tmp = dest.with_name(dest.name + ".part")
    args = ["-c:s", "srt", "-f", "srt"] if kind == "text" else ["-c", "copy", "-f", "sup"]
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(video),
                        "-map", f"0:{index}", *args, str(tmp)],
                       capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode or not tmp.exists() or tmp.stat().st_size < 500:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg: {r.stderr.strip()[-200:] or 'empty track'}")
    tmp.replace(dest)


OCR_FIXES = [
    (re.compile(r"\|"), "I"),
    (re.compile(r"\bl(?=(?:f|n|t|s|t's|'m|'ll|'d|'ve)\b)"), "I"),   # lf -> If, lt's -> It's
]


def ocr(sup: Path) -> Path:
    """PGS images -> SubRip text with pgsrip + tesseract."""
    exe = shutil.which("pgsrip") or str(Path(sys.executable).with_name("pgsrip"))
    r = subprocess.run([exe, "rip", "-l", "en", "-f", str(sup)], capture_output=True,
                       encoding="utf-8", errors="replace", timeout=3600)
    out = sup.with_suffix(".srt")
    if not out.exists():
        raise RuntimeError(f"OCR failed: {(r.stderr or r.stdout).strip()[-200:]}")
    text = out.read_text(encoding="utf-8", errors="replace")
    for pat, rep in OCR_FIXES:
        text = pat.sub(rep, text)
    out.write_text(text, encoding="utf-8")
    return out


def find_source(video: Path, cache: Path, own_names: set[str], subs_cfg: dict,
                read_through: list | None = None) -> Source:
    """Never raises: a video that cannot be read is a failed Source, so one odd file
    (permissions, a broken track) cannot stop a library run."""
    try:
        return _find_source(video, cache, own_names, subs_cfg, read_through)
    except Exception as e:
        return Source("failed", None, f"{type(e).__name__}: {e}")


def _find_source(video, cache, own_names, subs_cfg, read_through) -> Source:
    cache.mkdir(parents=True, exist_ok=True)
    ext = external_srt(video, own_names, subs_cfg["prefer_sdh"])
    dest = cache_path(cache, video, ext)
    if dest.exists():
        return Source("cached", dest)
    for old in cache.glob(f"{video_id(video)}-*"):
        old.unlink(missing_ok=True)       # an earlier version of this file
    if ext:
        shutil.copyfile(ext, dest)
        return Source("external", dest, ext.name)
    src = readable(video, read_through or [])
    pick = pick_stream(probe(src), subs_cfg["prefer_sdh"], subs_cfg["ocr"])
    if not pick:
        return Source("none", None, "no English dialogue subtitle (text or PGS)")
    index, kind = pick
    if kind == "text":
        extract(src, index, "text", dest)
        return Source("text", dest)
    sup = dest.with_name(dest.name[: -len(".srt")] + ".sup")
    extract(src, index, "pgs", sup)
    try:
        ocr(sup)
    finally:
        sup.unlink(missing_ok=True)
    return Source("pgs", dest)
