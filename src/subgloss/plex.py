"""Optional: ask Plex to rescan the folders we wrote to, so the new tracks appear
without a library scan. Needs plex.url and plex.token; plex.path_map translates
paths in this container to the paths Plex sees, when they differ."""
from __future__ import annotations

import logging
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

log = logging.getLogger("subgloss")


def map_path(path: str, mapping: dict[str, str]) -> str:
    for src, dst in sorted((mapping or {}).items(), key=lambda kv: -len(kv[0])):
        src = src.rstrip("/")
        if path == src or path.startswith(src + "/"):
            return dst.rstrip("/") + path[len(src):]
    return path


def _get(url: str, token: str) -> bytes:
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}X-Plex-Token={urllib.parse.quote(token)}",
                                 headers={"Accept": "application/xml"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def sections(base: str, token: str) -> list[tuple[str, list[str]]]:
    root = ET.fromstring(_get(f"{base}/library/sections", token))
    return [(d.get("key"), [loc.get("path") for loc in d.findall("Location")]) for d in root.findall("Directory")]


def refresh_folders(cfg, folders: set[Path]) -> None:
    p = cfg["plex"]
    if not p["url"] or not p["token"] or not folders:
        return
    base = p["url"].rstrip("/")
    try:
        secs = sections(base, p["token"])
        for folder in sorted(folders):
            path = map_path(str(folder), p["path_map"])
            for key, locs in secs:
                if any(path == loc or path.startswith(loc.rstrip("/") + "/") for loc in locs):
                    _get(f"{base}/library/sections/{key}/refresh?path={urllib.parse.quote(path)}", p["token"])
                    break
    except Exception as e:   # never let Plex stop a run
        log.warning(f"Plex refresh failed: {type(e).__name__}: {e}")
