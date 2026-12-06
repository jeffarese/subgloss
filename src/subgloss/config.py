"""Settings: a YAML file (subgloss.yml) plus SUBGLOSS_* environment overrides.

Every key has a default, so an empty file works. Environment variables use the
key path in capitals joined by "__", for example SUBGLOSS_LLM__MODEL=claude-haiku-5-5
or SUBGLOSS_LEVELS=rare,advanced.
"""
from __future__ import annotations

import copy
import os
import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

# Help levels, from the fewest hints to the most. A level shows its own words and
# every harder one: "advanced" includes everything "rare" shows.
LEVELS = {
    "rare": 1,       # archaic, literary, slang, jargon: words even C1 learners miss
    "advanced": 2,   # + C1 vocabulary, idioms, common words in an unusual sense
    "full": 3,       # + B2 words some learners still miss
}

DEFAULTS: dict[str, Any] = {
    "library": ["/media"],
    "native_language": "es-ES",          # or "en": English-only hints (plain-English explanations)
    "native_language_name": "",          # override the name used in prompts
    "levels": ["rare", "advanced", "full"],
    "file_names": {"rare": "hints-rare", "advanced": "hints-advanced", "full": "hints-full"},
    "hints": {
        "position": "top",               # top | inline
        "color": "#C8C8C8",
        "italic": True,
        "min_seconds": 6,
        "max_on_screen": 3,
        "max_per_line": 3,
        "repeat_after_minutes": 20,
        "expressions": True,
        "skip_cognates": True,
        "rare_threshold": 4.6,           # wordfreq Zipf: words more common than this never get a hint
    },
    "llm": {
        "provider": "anthropic",         # anthropic | openai | command | none
        "model": "claude-sonnet-5-5",
        "effort": "medium",
        "batch_size": 120,
        "workers": 4,
        "base_url": "",                  # openai: http://ollama:11434/v1
        "api_key": "",                   # openai: key, or "env:NAME" to read it from NAME
        "command": [],                   # command: argv; prompt on stdin, JSON on stdout
        "context_check": "expressions",  # expressions | off
        "timeout_seconds": 900,
    },
    "subtitles": {
        "ocr": True,
        "prefer_sdh": False,
        "extract_workers": 3,
    },
    "schedule": {
        "scan_every_hours": 6,
        "port": 8686,
        "group_size": 8,
        "webhook_token": "",             # if set, POST /webhook?token=... must match
    },
    "plex": {"url": "", "token": "", "path_map": {}},
    "path_map": {},                      # webhook path prefix -> path inside this container
    "read_through": [],                  # e.g. ["/mnt/disk*"] on Unraid: read from the disk, skip shfs
    "data_dir": "/config",
    "file_mode": "0664",
}


class ConfigError(ValueError):
    pass


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if v is None:
            continue          # a blank value in YAML ("api_key:") keeps the default
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _coerce(name: str, old: Any, raw: str) -> Any:
    if isinstance(old, bool):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(old, (int, float)):
        try:
            num = float(raw)
        except ValueError:
            raise ConfigError(f"{name}: expected a number, got {raw!r}") from None
        return int(num) if isinstance(old, int) and num.is_integer() else num
    if isinstance(old, list):
        if raw.strip().startswith("["):
            return yaml.safe_load(raw)
        return [x.strip() for x in raw.split(",") if x.strip()]
    if isinstance(old, dict):
        return yaml.safe_load(raw) or {}
    return raw


def _env_overrides(data: dict, environ: dict[str, str]) -> dict:
    for name, raw in environ.items():
        if not name.startswith("SUBGLOSS_") or name == "SUBGLOSS_CONFIG":
            continue
        path = [p.lower() for p in name[len("SUBGLOSS_"):].split("__")]
        node = data
        for p in path[:-1]:
            node = node.setdefault(p, {})
            if not isinstance(node, dict):
                raise ConfigError(f"{name}: {p} is not a section")
        node[path[-1]] = _coerce(name, node.get(path[-1], ""), raw)
    return data


@dataclass
class Config:
    data: dict
    path: Path | None = None

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    @property
    def levels(self) -> list[int]:
        """Selected levels as numbers, sorted (1 = rare ... 3 = full)."""
        return sorted(LEVELS[n] for n in self.data["levels"])

    def file_name(self, level: int) -> str:
        name = next(n for n, v in LEVELS.items() if v == level)
        return self.data["file_names"][name]

    @property
    def native(self) -> str:
        return self.data["native_language"]

    @property
    def native_name(self) -> str:
        return self.data["native_language_name"] or language_name(self.native)

    @property
    def english(self) -> bool:
        """English-only mode: hints explain the word in plain English."""
        return self.native.replace("_", "-").split("-")[0].lower() == "en"

    @property
    def data_dir(self) -> Path:
        return Path(self.data["data_dir"])

    def api_key(self) -> str | None:
        key = self.data["llm"]["api_key"] or ""
        if key.startswith("env:"):
            return os.environ.get(key[4:])
        return key or None


# tags a real subtitle file may carry: a track must never be named like one
RESERVED_NAMES = {"sdh", "hi", "cc", "forced", "default", "full", "en", "eng", "english", "srt", "ass", "sub"}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$", re.I)


def validate(data: dict) -> None:
    for key in ("hints", "llm", "subtitles", "schedule", "plex", "file_names"):
        if not isinstance(data.get(key), dict):
            raise ConfigError(f"{key}: expected a section of settings")
    if isinstance(data["levels"], str):
        data["levels"] = [x.strip() for x in data["levels"].split(",") if x.strip()]
    bad = [n for n in data["levels"] if n not in LEVELS]
    if bad or not data["levels"]:
        raise ConfigError(f"levels: choose from {', '.join(LEVELS)} (got {data['levels']})")
    if data["hints"]["position"] not in ("top", "inline"):
        raise ConfigError("hints.position must be top or inline")
    if data["llm"]["provider"] not in ("anthropic", "openai", "command", "none"):
        raise ConfigError("llm.provider must be anthropic, openai, command or none")
    if isinstance(data["llm"]["command"], str):
        data["llm"]["command"] = shlex.split(data["llm"]["command"])
    if data["llm"]["provider"] == "command" and not data["llm"]["command"]:
        raise ConfigError("llm.command is empty: give the program and its arguments as a list")
    if data["llm"]["provider"] == "openai" and not data["llm"]["base_url"]:
        raise ConfigError("llm.base_url is needed for the openai provider (e.g. http://ollama:11434/v1)")
    if data["llm"]["context_check"] not in ("expressions", "off"):
        raise ConfigError("llm.context_check must be expressions or off")
    if isinstance(data["library"], str):
        data["library"] = [data["library"]]
    names = [str(data["file_names"].get(n, "")) for n in LEVELS]
    for n in names:
        if not NAME_RE.match(n) or n.lower() in RESERVED_NAMES:
            raise ConfigError(f"file_names: {n!r} is not allowed: use letters, digits, - and _ "
                              f"(2-41 characters), and not a subtitle tag like sdh, hi, cc or forced")
    if len(set(names)) != len(names):
        raise ConfigError("file_names must all be different")
    if not isinstance(data["library"], list) or not all(isinstance(x, str) for x in data["library"]):
        raise ConfigError("library: expected a list of folders")
    if str(data["native_language"]).replace("_", "-").split("-")[0].lower() == "en":
        data["hints"]["skip_cognates"] = False   # an English explanation often shares the word's root


def load(path: str | os.PathLike | None = None, environ: dict[str, str] | None = None) -> Config:
    environ = dict(os.environ if environ is None else environ)
    path = path or environ.get("SUBGLOSS_CONFIG")
    if not path:
        for cand in ("subgloss.yml", "/config/subgloss.yml"):
            if Path(cand).exists():
                path = cand
                break
    raw: dict = {}
    if path and Path(path).exists():
        raw = yaml.safe_load(Path(path).read_text()) or {}
        if not isinstance(raw, dict):
            raise ConfigError(f"{path}: expected a mapping at the top")
    data = _env_overrides(_merge(DEFAULTS, raw), environ)
    if not path and "data_dir" not in raw and not environ.get("SUBGLOSS_DATA_DIR"):
        if not Path("/config").is_dir():
            data["data_dir"] = str(Path.home() / ".subgloss")
    validate(data)
    return Config(data, Path(path) if path else None)


LANGUAGES = {
    "ar": "Arabic", "bg": "Bulgarian", "ca": "Catalan", "cs": "Czech", "da": "Danish",
    "de": "German", "el": "Greek", "en": "English", "es": "Spanish", "eu": "Basque", "fa": "Persian",
    "fi": "Finnish", "fr": "French", "gl": "Galician", "he": "Hebrew", "hi": "Hindi",
    "hr": "Croatian", "hu": "Hungarian", "id": "Indonesian", "it": "Italian", "ja": "Japanese",
    "ko": "Korean", "nl": "Dutch", "no": "Norwegian", "pl": "Polish", "pt": "Portuguese",
    "ro": "Romanian", "ru": "Russian", "sk": "Slovak", "sr": "Serbian", "sv": "Swedish",
    "th": "Thai", "tr": "Turkish", "uk": "Ukrainian", "vi": "Vietnamese", "zh": "Chinese",
}
REGIONS = {
    "ES": "Spain", "MX": "Mexico", "AR": "Argentina", "CO": "Colombia", "CL": "Chile",
    "US": "United States", "GB": "United Kingdom", "AU": "Australia", "BR": "Brazil", "PT": "Portugal", "FR": "France", "BE": "Belgium",
    "CA": "Canada", "CH": "Switzerland", "DE": "Germany", "AT": "Austria", "IT": "Italy",
    "CN": "simplified characters", "TW": "traditional characters", "HK": "Hong Kong",
}


def language_name(code: str) -> str:
    """es-ES -> 'Spanish (Spain)'; unknown codes are returned as they are."""
    lang, _, region = code.replace("_", "-").partition("-")
    name = LANGUAGES.get(lang.lower())
    if not name:
        return code
    if region and region.upper() in REGIONS:
        return f"{name} ({REGIONS[region.upper()]})"
    return name
