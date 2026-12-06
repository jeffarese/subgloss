"""The two model tasks.

1. gloss_missing: words and expressions not yet in the glossary get a level and a
   short gloss, judged from one example line. Batches of ~120, run in parallel.
2. check_context: a gloss is made from the first line a key appears in and reused
   everywhere. That is fine for "bunt gasket" but not for expressions such as
   "hold on" (wait / grip / control) or "left is" ("all that's left is" is not
   "leave"). For each expression a film will show, the model sees the line and the
   one before and answers ok / fix (new gloss) / drop (literal use, no hint).
"""
from __future__ import annotations

import concurrent.futures as cf
from collections.abc import Callable

from .llm import LLMError, Provider, Truncated

GLOSS_PROMPT = """You help native {lang} speakers with roughly B2 English watch films and series with English subtitles.
For each English entry below (a word lemma, or a multi-word expression: idiom, phrasal verb, set phrase), with one line where it appears, give:
- "l": difficulty for that viewer:
  0 = no hint needed: proper name, brand, interjection or sound, a word a B2 learner knows, OCR garbage or not a real word,
      or a cognate a {lang} speaker understands at once: if your gloss is the same word in {lang} spelling, use 0
  1 = hard: archaic, literary, rare, slang, jargon (nautical, legal...): something a B2 or even C1 learner would not know
  2 = medium: C1 vocabulary, or a common word used here in an unusual sense
  3 = easier: a B2 word that some B2 viewers might still miss
  For expressions, judge the expression as a unit. Use 0 when a word-for-word {lang} translation already gives the meaning
  (come back, bite it, for the rest, abandon ship, find one's place), when it is a fragment rather than a set expression
  (good and), or when the line uses the words literally. Rate 1-3 only when the idiomatic meaning differs from the words.
- "g": a short {lang} gloss for the sense used in the line, 1-4 words ("" when l is 0)
Copy "w" exactly as given, one object per entry, in the same order.

Entries (entry TAB example line):
"""

# English-only mode (native_language: en): the hint explains the word in plain English.
GLOSS_PROMPT_EN = """You help learners of English (roughly B2, any native language) watch films and series with English subtitles.
For each English entry below (a word lemma, or a multi-word expression: idiom, phrasal verb, set phrase), with one line where it appears, give:
- "l": difficulty for that viewer:
  0 = no hint needed: proper name, brand, interjection or sound, a word a B2 learner knows, OCR garbage or not a real word
  1 = hard: archaic, literary, rare, slang, jargon (nautical, legal...): something a B2 or even C1 learner would not know
  2 = medium: C1 vocabulary, or a common word used here in an unusual sense
  3 = easier: a B2 word that some B2 viewers might still miss
  For expressions, judge the expression as a unit. Use 0 when the meaning is plain from the words themselves
  (come back, abandon ship, for the rest), when it is a fragment rather than a set expression (good and), or when the
  line uses the words literally. Rate 1-3 only when the idiomatic meaning differs from the words.
- "g": a plain-English explanation of the sense used in the line, in 1-5 everyday words a B2 learner knows:
  a common synonym or a tiny definition ("bodes" -> "is a sign of"; "savvy?" -> "understand?"). Never use the word
  itself or a word from the same family ("" when l is 0)
Copy "w" exactly as given, one object per entry, in the same order.

Entries (entry TAB example line):
"""

CONTEXT_PROMPT_EN = """Viewers are learning English. They watch with English subtitles, and a short plain-English explanation appears for some English expressions.
For each numbered item you get the expression as written, the line before, the line itself, and the explanation we plan to show. Answer with "v":
- "ok": the explanation fits what the expression means in this line
- "fix": the expression is there but means something else here; put a better explanation (1-5 everyday English words) in "g"
- "drop": the words do not form that expression here or are meant literally, so no hint is needed
  (for example "all that's left is" does not contain the phrasal verb "leave"; "the answer to the question" is not an idiom)
Return one object per item with its number "i"; "g" is "" unless "v" is "fix".

Items:
"""


def is_english(lang: str) -> bool:
    """lang is a language name as used in the prompts ("English", "English (United States)")."""
    return lang.split(" ", 1)[0].lower() == "english"


def _gloss_prompt(lang: str) -> str:
    return GLOSS_PROMPT_EN if is_english(lang) else GLOSS_PROMPT.format(lang=lang)


def _context_prompt(lang: str) -> str:
    return CONTEXT_PROMPT_EN if is_english(lang) else CONTEXT_PROMPT.format(lang=lang)


GLOSS_SCHEMA = {
    "type": "object",
    "properties": {"entries": {"type": "array", "items": {
        "type": "object",
        "properties": {"w": {"type": "string"}, "l": {"type": "integer"}, "g": {"type": "string"}},
        "required": ["w", "l", "g"], "additionalProperties": False}}},
    "required": ["entries"], "additionalProperties": False,
}

CONTEXT_PROMPT = """Viewers are native {lang} speakers learning English. They watch with English subtitles, and a short {lang} gloss appears for some English expressions.
For each numbered item you get the expression as written, the line before, the line itself, and the gloss we plan to show. Answer with "v":
- "ok": the gloss fits what the expression means in this line
- "fix": the expression is there but means something else here; put a better gloss (1-4 words, {lang}) in "g"
- "drop": the words do not form that expression here or are meant literally, so no hint is needed
  (for example "all that's left is" does not contain the phrasal verb "leave"; "the answer to the question" is not an idiom)
Return one object per item with its number "i"; "g" is "" unless "v" is "fix".

Items:
"""

CONTEXT_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"i": {"type": "integer"}, "v": {"type": "string", "enum": ["ok", "fix", "drop"]},
                       "g": {"type": "string"}},
        "required": ["i", "v", "g"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}

Log = Callable[[str], None]


def _entries(out) -> list[dict]:
    if isinstance(out, dict):
        out = out.get("entries") or out.get("items") or []
    return [o for o in out if isinstance(o, dict)]


def norm_key(w: str) -> str:
    return w.replace("\u2019", "'").replace("\u2018", "'").strip().lower()


def _gloss_batch(provider: Provider, lang: str, items: list[tuple[str, str]]) -> dict[str, dict]:
    """key -> entry for the keys the model answered (keys it left out are absent)."""
    lines = "\n".join(f"{w}\t{ex}" for w, ex in items)
    try:
        out = provider.complete_json(_gloss_prompt(lang) + lines, GLOSS_SCHEMA)
    except Truncated:
        if len(items) == 1:
            raise
        half = len(items) // 2
        return {**_gloss_batch(provider, lang, items[:half]), **_gloss_batch(provider, lang, items[half:])}
    asked = {norm_key(w): w for w, _ in items}
    res = {}
    for o in _entries(out):
        key = asked.get(norm_key(str(o.get("w", ""))))
        if key is None:
            continue
        try:
            level = max(0, min(3, int(o.get("l", 0))))
        except (TypeError, ValueError):
            continue
        g = str(o.get("g", "")).strip()
        res[key] = {"l": level, "g": g} if level and g else {"l": 0}
    return res


def _gloss_with_retry(provider: Provider, lang: str, items: list[tuple[str, str]]) -> dict[str, dict]:
    """One batch; keys the model left out are asked once more on their own, and if
    still missing are saved as level 0 so they are not asked about forever."""
    res = _gloss_batch(provider, lang, items)
    left = [it for it in items if it[0] not in res]
    if left:
        res.update(_gloss_batch(provider, lang, left))
        for w, _ in left:
            res.setdefault(w, {"l": 0, "omitted": True})
    return res


def gloss_missing(glossary, examples: dict[str, str], provider: Provider, lang: str,
                  batch: int = 120, workers: int = 4, log: Log = print) -> set[str]:
    """Gloss every key of examples that the glossary lacks. Returns the keys that are
    still missing because their batch failed: videos using them should be redone."""
    missing = [(w, examples[w]) for w in glossary.missing(examples)]
    if not missing:
        return set()
    chunks = [missing[i:i + batch] for i in range(0, len(missing), batch)]
    log(f"glossing {len(missing)} new words and expressions ({len(chunks)} call{'s' * (len(chunks) > 1)})")
    failed: set[str] = set()
    with cf.ThreadPoolExecutor(max(1, workers)) as pool:
        futs = {pool.submit(_gloss_with_retry, provider, lang, c): c for c in chunks}
        for f in cf.as_completed(futs):
            try:
                res = f.result()
            except LLMError as e:
                if e.fatal:
                    for other in futs:
                        other.cancel()
                    raise
                log(f"  batch failed, will retry next run: {e}")
                failed.update(w for w, _ in futs[f])
                continue
            except Exception as e:   # a provider bug must not stop the run
                log(f"  batch failed ({type(e).__name__}: {e}), will retry next run")
                failed.update(w for w, _ in futs[f])
                continue
            glossary.update(res)
    return failed


def check_context(items: list[dict], provider: Provider, lang: str, batch: int = 80,
                  log: Log = print) -> dict[int, str | None]:
    """items: {"i", "surface", "prev", "line", "gloss"}. Returns i -> gloss to use,
    "" to drop the hint, for every item the model answered."""
    out: dict[int, str] = {}
    for n in range(0, len(items), batch):
        chunk = items[n:n + batch]
        text = "\n".join(f'{it["i"]}. "{it["surface"]}" | before: {it["prev"] or "-"} | line: {it["line"]} '
                         f'| gloss: {it["gloss"]}' for it in chunk)
        try:
            res = provider.complete_json(_context_prompt(lang) + text, CONTEXT_SCHEMA)
        except LLMError as e:
            if e.fatal:
                raise
            log(f"  context check failed for {len(chunk)} hints, keeping their glosses: {e}")
            continue
        except Exception as e:
            log(f"  context check failed ({type(e).__name__}: {e}), keeping the glosses")
            continue
        by_i = {it["i"]: it for it in chunk}
        for o in _entries(res):
            try:
                i = int(o.get("i"))
            except (TypeError, ValueError):
                continue
            if i not in by_i:
                continue
            v = o.get("v")
            if v == "ok":
                out[i] = by_i[i]["gloss"]
            elif v == "drop":
                out[i] = ""
            elif v == "fix" and str(o.get("g", "")).strip():
                out[i] = str(o["g"]).strip()
    return out
