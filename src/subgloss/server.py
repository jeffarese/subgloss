"""`subgloss serve`: scan the library on a schedule, take Radarr/Sonarr webhooks for
new and upgraded files, and show a status page.

  GET  /              status page
  GET  /api/status    the same as JSON
  POST /webhook       Radarr / Sonarr "Connect > Webhook" (On Import, On Upgrade)
  POST /scan          start a library scan now
"""
from __future__ import annotations

import html
import json
import logging
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import Config
from .llm import LLMError
from .pipeline import Engine, display
from .plex import map_path

log = logging.getLogger("subgloss")


def webhook_paths(payload: dict, path_map: dict[str, str]) -> list[str]:
    """Video files (or folders) named by a Radarr or Sonarr webhook. Only imports
    (Download, which upgrades also send) and renames name a file to work on: Grab,
    Test, deletes and health events are ignored."""
    if not isinstance(payload, dict) or payload.get("eventType") not in ("Download", "Rename"):
        return []
    out = []
    movie, mf = payload.get("movie") or {}, payload.get("movieFile")
    if mf:
        out.append(mf.get("path") or f'{movie.get("folderPath", "")}/{mf.get("relativePath", "")}')
    series = payload.get("series") or {}
    for ef in [payload.get("episodeFile"), *(payload.get("episodeFiles") or [])]:
        if ef:
            out.append(ef.get("path") or f'{series.get("path", "")}/{ef.get("relativePath", "")}')
    if not out:
        folder = movie.get("folderPath") or series.get("path")
        if folder:
            out.append(folder)
    return [map_path(p, path_map) for p in dict.fromkeys(out) if p.strip("/")]


def inside(path: str, roots: list[str]) -> bool:
    p = Path(path).resolve()
    return any(p == Path(r).resolve() or Path(r).resolve() in p.parents for r in roots)


class Service:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.engine = Engine(cfg)
        self.queue: queue.Queue[str] = queue.Queue()
        self.scan_now = threading.Event()
        self.busy = ""
        self.last_scan = 0.0
        self.error = ""

    def worker(self) -> None:
        every = self.cfg["schedule"]["scan_every_hours"] * 3600
        self.scan_now.set()
        while True:
            if self.scan_now.is_set() or (every and time.time() - self.last_scan > every):
                self.scan_now.clear()
                self._run("scanning the library", lambda: self.engine.scan())
                self.last_scan = time.time()
            try:
                first = self.queue.get(timeout=30)
            except queue.Empty:
                continue
            paths = [first]
            while not self.queue.empty():
                paths.append(self.queue.get_nowait())
            time.sleep(5)  # let Radarr finish moving companion files
            self._run(f"new files: {len(paths)}", lambda p=paths: self.engine.scan(roots=p, retry=True))

    def _run(self, what: str, fn) -> None:
        self.busy = what
        try:
            fn()
            self.error = ""
        except LLMError as e:
            self.error = str(e)
            log.error(f"stopped: {e}")
        except Exception as e:  # keep the service alive; the next run retries
            self.error = f"{type(e).__name__}: {e}"
            log.exception("run failed")
        finally:
            self.busy = ""

    def status(self) -> dict:
        s = self.engine.state.summary()
        return {
            **s, "busy": self.busy, "queued": self.queue.qsize(), "error": self.error,
            "glossary": len(self.engine.glossary), "language": self.cfg.native_name,
            "levels": self.cfg["levels"], "provider": self.cfg["llm"]["provider"],
            "model": self.cfg["llm"]["model"] if self.cfg["llm"]["provider"] != "none" else "",
        }


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>subgloss</title><meta http-equiv="refresh" content="20">
<style>
body{{font:15px/1.5 system-ui,sans-serif;background:#0f1115;color:#e6e6e6;max-width:760px;margin:40px auto;padding:0 20px}}
h1{{font-weight:650;letter-spacing:-.02em}} h1 span{{color:#8a8f98;font-weight:400;font-size:.6em;margin-left:.4em}}
.cards{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:24px 0}}
.card{{background:#181b21;border-radius:12px;padding:14px 16px}} .card b{{display:block;font-size:1.6em}}
.card small,.muted{{color:#8a8f98}} table{{width:100%;border-collapse:collapse}}
td{{padding:7px 4px;border-bottom:1px solid #22262d}} .ok{{color:#7bd88f}} .none{{color:#8a8f98}} .failed{{color:#ff7a7a}}
.err{{background:#3a1d1d;border-radius:10px;padding:10px 14px}} code{{color:#c8c8c8;font-style:italic}}
</style>
<h1>subgloss<span>{language} hints · {levels}</span></h1>
{error}
<div class="cards">
<div class="card"><b>{ok}</b><small>videos with hints</small></div>
<div class="card"><b>{none}</b><small>no English subtitle</small></div>
<div class="card"><b>{glossary:,}</b><small>glossary entries</small></div>
<div class="card"><b>{hints:,}</b><small>hints written</small></div>
</div>
<p class="muted">{busy} · model: {model}</p>
<table>{rows}</table>
</html>"""


def page(st: dict) -> str:
    rows = "".join(
        f'<tr><td>{html.escape(display(Path(r["path"])))}</td><td class="{r["status"]}">{r["status"]}</td>'
        f'<td class="muted">{html.escape(r["counts"] or "")}</td><td class="muted">{r["updated"]}</td></tr>'
        for r in st["recent"])
    v = st["videos"]
    return PAGE.format(
        language=html.escape(st["language"]), levels=html.escape(" / ".join(st["levels"])),
        error=f'<p class="err">{html.escape(st["error"])}</p>' if st["error"] else "",
        ok=v.get("ok", 0), none=v.get("none", 0), glossary=st["glossary"], hints=st["hints"],
        busy=html.escape(st["busy"] or "idle") + (f' · {st["queued"]} queued' if st["queued"] else ""),
        model=html.escape(st["model"] or st["provider"]), rows=rows)


def make_handler(svc: Service):
    token = svc.cfg["schedule"].get("webhook_token", "")

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: str, ctype: str = "application/json") -> None:
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):
            log.debug(fmt % args)

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/":
                return self._send(200, page(svc.status()), "text/html")
            if path == "/api/status":
                return self._send(200, json.dumps(svc.status()))
            self._send(404, '{"error": "not found"}')

        def do_POST(self):
            url = urlparse(self.path)
            if token and parse_qs(url.query).get("token", [""])[0] != token:
                return self._send(403, '{"error": "bad token"}')
            if url.path == "/scan":
                svc.scan_now.set()
                return self._send(202, '{"queued": "scan"}')
            if url.path != "/webhook":
                return self._send(404, '{"error": "not found"}')
            try:
                n = max(0, min(int(self.headers.get("Content-Length", 0)), 1_000_000))
                payload = json.loads(self.rfile.read(n) or b"{}")
            except (ValueError, json.JSONDecodeError):
                return self._send(400, '{"error": "bad json"}')
            paths = webhook_paths(payload, svc.cfg["path_map"])
            accepted = [p for p in paths if inside(p, svc.cfg["library"])]
            for p in accepted:
                svc.queue.put(p)
            for p in set(paths) - set(accepted):
                log.warning(f"webhook path outside the library, ignored: {p} (set path_map?)")
            self._send(202, json.dumps({"queued": accepted}))

    return Handler


def serve(cfg: Config) -> None:
    svc = Service(cfg)
    threading.Thread(target=svc.worker, daemon=True, name="worker").start()
    port = cfg["schedule"]["port"]
    httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(svc))
    log.info(f"listening on :{port} (status page, POST /webhook, POST /scan)")
    httpd.serve_forever()
