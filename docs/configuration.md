# Configuration reference

subgloss reads `subgloss.yml` from the path in `SUBGLOSS_CONFIG`, else `./subgloss.yml`, else
`/config/subgloss.yml` (the Docker default). Every key is optional.

Any key can also be set as an environment variable: `SUBGLOSS_` + the key path in capitals, with
`__` between levels. Lists are comma-separated, and maps are written in YAML.

```sh
SUBGLOSS_LEVELS=rare,advanced
SUBGLOSS_HINTS__COLOR="#FFE08A"
SUBGLOSS_LLM__MODEL=claude-haiku-5-5
SUBGLOSS_PATH_MAP="{/movies: /media/movies}"
```

## Library and language

| Key | Default | |
| --- | --- | --- |
| `library` | `[/media]` | Folders to scan, searched recursively. Movies and series both work. Extras folders (`Featurettes`, `Trailers`…) and `-sample` files are skipped. |
| `native_language` | `es-ES` | The language of the hints, as a BCP 47 code. `en` (or `en-US`, `en-GB`) is English-only mode: each hint is a plain-English explanation (*bodes = is a sign of*). Spanish ships with a ready-made glossary; other languages start empty and fill up as you go. |
| `native_language_name` | | Overrides the name used in the prompts, e.g. `"Spanish (Rioplatense)"`. |
| `levels` | `[rare, advanced, full]` | The tracks to write. Each level includes the harder ones. |
| `file_names` | `hints-rare`, `hints-advanced`, `hints-full` | Track names: `<video>.en.<name>.srt`. Players show the name next to "English". |
| `data_dir` | `/config` (Docker), else `~/.subgloss` | Glossary, state database and cached subtitles. |
| `file_mode` | `0664` | Permissions of the files written next to videos. |

## Hints

| Key | Default | |
| --- | --- | --- |
| `hints.position` | `top` | `top`: on their own lines at the top of the screen (SubRip `{\an8}`). `inline`: under the dialogue line, for players that ignore positioning. |
| `hints.color` | `#C8C8C8` | Text colour; `""` for none. |
| `hints.italic` | `true` | |
| `hints.min_seconds` | `6` | A hint stays on screen at least this long, even when its line is shorter (top position). |
| `hints.max_on_screen` | `3` | Hint lines at the top at once; the oldest goes first. |
| `hints.max_per_line` | `3` | Hints per dialogue line, hardest first. |
| `hints.repeat_after_minutes` | `20` | A word is hinted again only after this long. |
| `hints.expressions` | `true` | Look for idioms and phrasal verbs. |
| `hints.skip_cognates` | `true` | No hint when the gloss is the same word in your spelling. Always off in English-only mode. |
| `hints.rare_threshold` | `4.6` | [Zipf frequency](https://github.com/rspeer/wordfreq#usage) above which a word is considered known. Lower it for fewer hints. |

## Model

| Key | Default | |
| --- | --- | --- |
| `llm.provider` | `anthropic` | `anthropic`, `openai`, `command` or `none`. |
| `llm.model` | `claude-sonnet-5-5` | Model name for the provider. |
| `llm.effort` | `medium` | Anthropic only: `low`, `medium`, `high`; `""` to leave it out. |
| `llm.api_key` | | A key, or `env:NAME` to read it from a variable. Anthropic also reads `ANTHROPIC_API_KEY`. |
| `llm.base_url` | | `openai` provider: e.g. `http://ollama:11434/v1`, `https://openrouter.ai/api/v1`. |
| `llm.command` | | `command` provider: argv as a list. The prompt goes to stdin; JSON is expected on stdout. The `claude -p --output-format json` envelope is unwrapped. |
| `llm.batch_size` | `120` | Words per glossing call. A reply that hits the output limit is split and retried. |
| `llm.workers` | `4` | Glossing calls in parallel. |
| `llm.context_check` | `expressions` | Check each expression in its own line before writing (`off` to skip). |
| `llm.timeout_seconds` | `900` | |

### Examples

```yaml
# Claude (default)
llm:
  provider: anthropic
  model: claude-sonnet-5-5
```

```yaml
# Ollama, fully local
llm:
  provider: openai
  base_url: http://ollama:11434/v1
  model: qwen3:14b
  workers: 1
```

```yaml
# The Claude Code CLI, with your Claude subscription
llm:
  provider: command
  command: ["claude", "-p", "--output-format", "json"]
```

## Subtitles

| Key | Default | |
| --- | --- | --- |
| `subtitles.ocr` | `true` | Read image subtitles (PGS) with OCR. |
| `subtitles.prefer_sdh` | `false` | Prefer SDH/hearing-impaired tracks. Sound descriptions are removed either way. |
| `subtitles.extract_workers` | `3` | Videos read at once. Reading an image track scans the whole file, so this is disk-bound. |
| `read_through` | `[]` | Faster paths to the same files. On Unraid, `"/media=/mnt/disk*/media"` (with `/mnt` mounted read-only) reads the array disk directly instead of going through the shfs user share, about 3× faster. |

## Service, webhooks and Plex

| Key | Default | |
| --- | --- | --- |
| `schedule.scan_every_hours` | `6` | `0` scans only at start and when asked. |
| `schedule.port` | `8686` | Status page, `POST /webhook`, `POST /scan`. |
| `schedule.webhook_token` | | If set, POST requests need `?token=…`. Set one: the service listens on every interface, and without it anyone on your network can queue scans. |
| `schedule.group_size` | `8` | Videos glossed together (fewer, larger model calls). |
| `path_map` | `{}` | Paths in Radarr/Sonarr webhooks → paths in this container. Paths outside `library` are refused. |
| `plex.url`, `plex.token` | | Refresh each folder in Plex after writing, so new tracks appear without a library scan. |
| `plex.path_map` | `{}` | Paths in this container → paths Plex sees, when they differ. |
