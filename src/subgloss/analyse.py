"""Find the words and expressions worth a hint in English subtitles. All local.

spaCy lemmatises and drops names; wordfreq keeps only words rarer than a threshold
(plus archaic forms); a Wiktionary list of ~23k multi-word entries finds idioms and
phrasal verbs, with slots for one's / someone / oneself.
"""
from __future__ import annotations

import gzip
import re
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path

import srt
from wordfreq import zipf_frequency

ARCHAIC = {"ye", "thee", "thou", "thy", "thine", "aye", "nay", "'tis", "'twas",
           "o'er", "e'er", "ne'er", "hath", "doth", "art", "wilt", "shalt",
           "ere", "whence", "hence", "thither", "hither", "yon", "yonder", "lest"}
SKIP_ENTS = {"PERSON", "GPE", "ORG", "NORP", "LOC", "FAC", "PRODUCT", "WORK_OF_ART"}

TAG_RE = re.compile(r"<[^>]+>|\{[^}]*\}")
SDH_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)|^\s*[A-Z][A-Z .'-]+:\s*", re.M)
WORD_RE = re.compile(r"[A-Za-z][A-Za-z']*")

POSS = {"my", "your", "his", "her", "its", "our", "their", "one's"}
REFL = {"myself", "yourself", "himself", "herself", "itself", "ourselves",
        "yourselves", "themselves", "oneself"}
FUNCTION_WORDS = set("""a an the i you he she it we they me him us them this that these those
there here what who which how why when where of on in at to for from by with about as or and
but not no so if do does did be is am are was were been have has had can could will would
shall should may might must all any some one ones yes oh well just very now then too also
much many more most little lot bit than up down out off over again get got go going""".split())
OBJ_WORDS = {"someone", "somebody", "something", "sb", "sth", "someplace"}


@dataclass(frozen=True)
class Found:
    """One candidate in one cue: the text as written, its glossary key (a lemma, or an
    expression with spaces), and its token span in the cue."""
    surface: str
    key: str
    start: int
    end: int

    @property
    def is_expression(self) -> bool:
        return " " in self.key


def read_srt(path: str | Path) -> list[srt.Subtitle]:
    raw = Path(path).read_bytes()
    encodings = ["utf-8-sig", "cp1252", "latin-1"]
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        encodings.insert(0, "utf-16")
    for enc in encodings:
        try:
            return list(srt.parse(raw.decode(enc)))
        except (UnicodeDecodeError, srt.SRTParseError):
            continue
    raise ValueError(f"cannot parse {path} as SubRip")


def clean(text: str) -> str:
    """Cue text without tags, sound descriptions or speaker labels, on one line."""
    return SDH_RE.sub(" ", TAG_RE.sub("", text)).replace("\n", " ")


@lru_cache(maxsize=1)
def nlp():
    import spacy
    return spacy.load("en_core_web_sm", disable=["parser"])


@lru_cache(maxsize=1)
def idioms() -> dict[str, list[tuple[str, list[str]]]]:
    """first word -> [(phrase, words)] from the bundled Wiktionary list."""
    ref = resources.files("subgloss") / "data" / "idioms.en.txt.gz"
    out: dict[str, list[tuple[str, list[str]]]] = {}
    with ref.open("rb") as fh, gzip.open(fh, "rt", encoding="utf-8") as lines:
        for line in lines:
            phrase = line.strip().lower()
            if not phrase:
                continue
            words = phrase.replace("-", " - ").split()
            if words[0] in OBJ_WORDS or words[0] in ("one's", "oneself"):
                continue
            if all(w in FUNCTION_WORDS or w in OBJ_WORDS or w in POSS for w in words):
                continue   # "of a", "i do", "on the": noise
            out.setdefault(words[0], []).append((phrase, words))
    return out


def tokens(doc) -> list[list]:
    """spaCy tokens with hyphenated words joined: [text, lower, lemma, pos, ent]."""
    out: list[list] = []
    for t in doc:
        if out and t.text == "-" and not doc[t.i - 1].whitespace_ and not t.whitespace_:
            out[-1] = [out[-1][0] + "-", None, None, out[-1][3], ""]
            continue
        if out and out[-1][1] is None:
            txt = out[-1][0] + t.text
            out[-1] = [txt, txt.lower(), txt.lower(), t.pos_, ""]
            continue
        out.append([t.text, t.text.lower(), (t.lemma_ or t.text).lower(), t.pos_, t.ent_type_])
    return [x for x in out if x[1] is not None]


def _match(words: list[str], toks: list[list], i: int) -> int | None:
    """End index if the phrase words match toks from i, else None."""
    if not words:
        return i
    w, rest = words[0], words[1:]
    if i >= len(toks) or w == "-":
        return None
    if w == "one's":
        if toks[i][1] in POSS:
            return _match(rest, toks, i + 1)
        if i + 1 < len(toks) and toks[i + 1][1] == "'s":
            return _match(rest, toks, i + 2)
        return None
    if w == "oneself":
        return _match(rest, toks, i + 1) if toks[i][1] in REFL else None
    if w in OBJ_WORDS:
        for n in (1, 2, 3):
            if i + n <= len(toks) and all(WORD_RE.fullmatch(t[0]) for t in toks[i:i + n]):
                e = _match(rest, toks, i + n)
                if e is not None:
                    return e
        return None
    if toks[i][1] == w or toks[i][2] == w:
        return _match(rest, toks, i + 1)
    return None


def find_idioms(toks: list[list]) -> list[tuple[int, int, str]]:
    """Longest non-overlapping expressions: (start, end, phrase)."""
    idx, hits = idioms(), []
    for i, t in enumerate(toks):
        for key in {t[1], t[2]}:
            for phrase, words in idx.get(key, ()):
                e = _match(words[1:], toks, i + 1)
                if e is not None and e - i >= 2:
                    hits.append((i, e, phrase))
    hits.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
    taken: set[int] = set()
    out = []
    for a, b, ph in hits:
        if not taken.intersection(range(a, b)):
            taken.update(range(a, b))
            out.append((a, b, ph))
    return out


def analyse(subs: list[srt.Subtitle], rare_threshold: float = 4.6,
            expressions: bool = True) -> tuple[list[list[Found]], dict[str, str]]:
    """Candidates per cue, and key -> first line it appears in (the example the
    glossary is built from)."""
    per_cue: list[list[Found]] = []
    examples: dict[str, str] = {}
    texts = [clean(s.content) for s in subs]
    for doc, text in zip(nlp().pipe(texts, batch_size=256), texts):
        toks, found = tokens(doc), []
        for i, (txt, low, lemma, pos, ent) in enumerate(toks):
            if not WORD_RE.fullmatch(txt.replace("-", "")) or ent in SKIP_ENTS:
                continue
            archaic = low in ARCHAIC
            if pos == "PROPN" and not archaic:
                continue
            if len(lemma) < 3 and not archaic:
                continue
            z = max(zipf_frequency(lemma, "en"), zipf_frequency(low, "en"))
            if z >= rare_threshold and not archaic:
                continue
            key = low if archaic else lemma
            found.append(Found(txt, key, i, i + 1))
            examples.setdefault(key, text.strip()[:120])
        if expressions:
            for a, b, phrase in find_idioms(toks):
                surface = " ".join(t[0] for t in toks[a:b]).replace(" '", "'").replace(" n't", "n't")
                found.append(Found(surface, phrase, a, b))
                examples.setdefault(phrase, text.strip()[:120])
        per_cue.append(found)
    return per_cue, examples
