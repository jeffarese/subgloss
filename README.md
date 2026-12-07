<p align="center">
  <img src="docs/images/logo.svg" alt="subgloss" width="360">
</p>

<p align="center">
  <b>Improve your English with the films you already own.</b><br>
  Extra English subtitle tracks for Plex, Jellyfin and Emby, with a short hint in <i>your</i> language (or in plain English) above the words and idioms that trip learners up.
</p>

<p align="center">
  <a href="https://github.com/jeffarese/subgloss/actions/workflows/ci.yml"><img src="https://github.com/jeffarese/subgloss/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
  <a href="https://github.com/jeffarese/subgloss/pkgs/container/subgloss"><img src="https://img.shields.io/badge/docker-ghcr.io%2Fjeffarese%2Fsubgloss-2496ED?logo=docker&logoColor=white" alt="Docker image"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+">
</p>

<p align="center">
  <img src="docs/images/hero.gif" alt="Tia Dalma in her candlelit hut in Dead Man's Chest, saying 'A great sailor until he ran afoul of that which vex all men.' The English line stays at the bottom; at the top, in grey italics, the rare track's hints cycle through Spanish (ran afoul of = topar con; vex = irritar, molestar), French, German, Italian, Portuguese, Japanese and English-only" width="100%">
  <br><sub>The real frame and the real <code>hints-rare</code> track, in seven languages. <i>Pirates of the Caribbean: Dead Man's Chest</i> © Disney.</sub>
</p>

It started on a movie night with *Pirates of the Caribbean: Dead Man's Chest* and English
subtitles. Ten minutes in: *bodes*, *'twixt*, *make fast the bunt gasket*, *letters of marque*.
Pausing to look words up kills the film; switching to dubbed subtitles kills the English.

**subgloss** reads the English subtitles of every film and episode in your library, finds the words
and expressions a learner is likely to miss, and writes new subtitle tracks with a short gloss in
your own language at the top of the screen. The dialogue stays exactly as it was. Pick the track
in Plex like any other subtitle, and switch it off when you don't need it.

- **Works on every client.** It's an ordinary `.srt` file next to the video, so it works on the TV app,
  the phone and the browser. There's no extension or player plugin.
- **Three levels, one track each.** `rare` shows only the hard stuff, and `full` helps with anything
  above B2. Choose per film, or per person on the sofa.
- **Idioms, not just words.** 23,000 Wiktionary expressions (*mark my words*, *walk the plank*,
  *ran afoul of*), each checked in its own line, so *"Time's **run out**"* and *"**Run out** the cannons!"* get different glosses.
- **Made for real libraries.** Blu-ray discs only carry image subtitles (PGS), so subgloss reads them
  with OCR. New files are picked up from Radarr and Sonarr, and upgraded files are redone.
- **Cheap to run.** Each word is glossed once for your whole library, not once per film.
  Spanish ships with a ready-made glossary of 30,000 entries, and most films then need one or two model calls.
- **Any language, or English only.** Hints can be in Spanish, French, German, Japanese or
  [any other language](#your-language), or be short plain-English explanations for learners who'd
  rather stay in English (*savvy = understand?*).

## Three levels: pick a track, change it any time

| Level | Shows | Track file | *Dead Man's Chest* (es-ES) |
| --- | --- | --- | ---: |
| `rare` | archaic, literary and dialect words, slang, jargon: what even advanced learners miss | `Movie.en.hints-rare.srt` | 88 hints |
| `advanced` | + C1 vocabulary, idioms, common words in an unusual sense | `Movie.en.hints-advanced.srt` | 299 hints |
| `full` | + B2 words that some learners still miss | `Movie.en.hints-full.srt` | 638 hints |

Each level includes the ones above it. Write all three, or only the ones you want (`levels: [advanced]`).

A hint appears the first time its word is used, and again only after 20 minutes. At most three
hints show for each line, and each stays at least 6 seconds, so a fast line can't take it away.
When several hints are on screen at once, they stack at the top, oldest first.

## The rare track, in seven languages

Real output, not a mock-up: subgloss ran on *Pirates of the Caribbean: Dead Man's Chest* once per
language, and these are hints from each run's `hints-rare` track, the level with the fewest hints.
The last row is [English-only mode](#english-only).

**Sailors' jargon**

> Make fast the bunt **gasket**! · Keep your **loof**. · Letters of **marque**. · Jack will be free, a **privateer** …

| | *gasket* | *loof* | *marque* | *privateer* |
| --- | --- | --- | --- | --- |
| Español | cabo de enrollar vela | orza (rumbo) | patente de corso | corsario |
| Français | garcette de ris | lof (barre au vent) | lettre de marque | corsaire |
| Deutsch | Zeising (Segel) | Luv | Kaperbrief (Marke) | Freibeuter, Kaperfahrer |
| Italiano | legaccio di vela | orza (nautico) | corsa (lettera di corsa) | corsaro |
| Português (BR) | cabo de rizar vela | bolina (náutico) | carta de corso | corsário |
| 日本語 | 帆を縛る索 | 船首の風上側 | 私掠免許 | 私掠船員 |
| English only | rope tying a furled sail | side of ship facing wind | official permission to attack ships | legal pirate for a government |

**Archaic words**

> Will **ye** serve? · Down on your **marrowbones** and pray. · … unresolved business **'twixt** him and his twice-cursed pirate father · **By your leave**, Mr. Turner.

| | *ye* | *marrowbones* | *'twixt* | *by your leave* |
| --- | --- | --- | --- | --- |
| Español | vosotros / tú (arcaico) | rodilla (arcaico) | entre | con su permiso |
| Français | vous (archaïque) | genou (arch.) | entre (archaïque) | avec votre permission |
| Deutsch | ihr, du (alt) | Knie | zwischen (alt) | mit Verlaub |
| Italiano | voi (arcaico) | ginocchia (arcaico) | tra (arcaico) | con permesso |
| Português (BR) | vós, vocês | joelho (arcaico) | entre | com sua permissão |
| 日本語 | おまえ(古語) | 膝(古語) | 〜の間(古語) | 恐れ入りますが |
| English only | you | knee | between | with your permission |

**Idioms, literary words and insults**

> Mark my words, what **bodes** ill for Jack Sparrow … · He **shanghaied** you into service, eh? · A great sailor until he **ran afoul of** that which vex all men. · Come to negotiate, eh, have you, you slimy **git**?

| | *bodes* | *shanghaied* | *ran afoul of* | *git* |
| --- | --- | --- | --- | --- |
| Español | augurar | reclutar a la fuerza | topar con | imbécil, capullo |
| Français | présager | enrôler de force | se heurter à | crétin (injure) |
| Deutsch | verheißen | zwangsrekrutieren | in Konflikt geraten mit | Mistkerl |
| Italiano | presagire | arruolare con la forza | incorrere in guai con | idiota, farabutto |
| Português (BR) | pressagiar | recrutar à força | entrar em conflito com | cretino (gíria) |
| 日本語 | 前兆となる | 無理やり船員にする | 〜と揉める | ろくでなし |
| English only | be a sign of | force into ship service | get into trouble with | annoying, unpleasant person |

Each run took 7 model calls for the whole film, and wrote 77 to 104 rare hints depending on the
language. The other two levels add the C1 and B2 words on top.

### More films

Lines from other films in the same library, picked from the rare tracks of a few hundred films. Each line
went through subgloss (with the line before it, for the context check) once per language. A dash
means that run showed no rare hint, for one of two reasons: the English-only run put *scrappy* in the
`advanced` track, and the French gloss for *charnel* was *charnier*, a cognate, so no hint was needed.
Each still shows the real frame of the line with one language's hint; the tables below them have
all seven. Stills © their studios.

**Period pieces**

<p align="center">
  <img src="docs/images/films-period.jpg" alt="Four stills with their line and rare hint: Frankenstein, 'charnel = where dead bodies are kept' (English only); The Grand Budapest Hotel, 'vouchsafe = garantir, accorder' (French); Poor Things, 'cogitate = 熟考する' and 'perambulate = 歩き回る' (Japanese); The Last Voyage of the Demeter, 'nor'easter = vento di nordest' (Italian)" width="100%">
</p>

> *Frankenstein* (2025): I am... the child of a **charnel** house.<br>
> *The Grand Budapest Hotel* (2014): Surrender lawfully and I will personally **vouchsafe** your fair treatment.<br>
> *Poor Things* (2023): **perambulate** on ideas that are wrong...<br>
> *The Last Voyage of the Demeter* (2023): Making about 12 knots on the **nor'easter**.

| | *charnel* | *vouchsafe* | *perambulate* | *nor'easter* |
| --- | --- | --- | --- | --- |
| Español | osario, mortuorio | garantizar, conceder | deambular | viento del nordeste |
| Français | — | garantir, accorder | déambuler | vent/tempête du nord-est |
| Deutsch | Leichen-, Beinhaus- | gewähren, zusichern | umherwandern | Nordostwind/-sturm |
| Italiano | ossario, di morte | garantire, concedere | vagare, passeggiare | vento di nordest |
| Português (BR) | de ossário, mortuário | garantir, conceder | vagar, andar sem rumo | vento nordeste |
| 日本語 | 納骨堂の | 保証する | 歩き回る | 北東の強風 |
| English only | where dead bodies are kept | promise to give | walk around | strong northeast wind or storm |

**Slang**

<p align="center">
  <img src="docs/images/films-slang.jpg" alt="Four stills with their line and rare hint: Sinners, 'haint = fantasma, espíritu' (Spanish); Killers of the Flower Moon, 'yegg = Safeknacker, Einbrecher' (German); The Irishman, 'vig = juros de agiota' (Portuguese); Hamilton, 'scrappy = combatif, hargneux' (French)" width="100%">
</p>

> *Sinners* (2025): This a **haint** we're dealin' with, Smoke. Or worse.<br>
> *Killers of the Flower Moon* (2023): You need a **yegg** man…<br>
> *The Irishman* (2019): I don't wanna ask anybody when they're gonna charge me a **vig**,<br>
> *Hamilton* (2020): Hey, yo, I'm just like my country / I'm young, **scrappy** and hungry

| | *haint* | *yegg* | *vig* | *scrappy* |
| --- | --- | --- | --- | --- |
| Español | fantasma, espíritu | ladrón de cajas fuertes | comisión del usurero | peleón, aguerrido |
| Français | fantôme, esprit | cambrioleur (argot) | intérêts d'usurier | combatif, hargneux |
| Deutsch | Geist, Spuk | Safeknacker, Einbrecher | Wucherzinsen | kämpferisch, zäh |
| Italiano | spirito, fantasma | scassinatore | interesse usurario | combattivo, grintoso |
| Português (BR) | assombração, fantasma | arrombador de cofres | juros de agiota | brigão, determinado |
| 日本語 | 幽霊(方言) | 金庫破り | 高利の利息 | 闘志ある |
| English only | ghost or spirit (Southern US) | safe-cracker, burglar | interest paid to a loan shark | — |

**Idioms and invented words**

<p align="center">
  <img src="docs/images/films-idioms.jpg" alt="Four stills with their line and rare hint: Back to the Future, 'make like a tree = leave (joke: leaf)' (English only); Se7en, 'no skin off our teeth = 痛くも痒くもない' (Japanese); Wonka, 'tickety-boo = tudo em ordem' (Portuguese); Fantastic Mr. Fox, 'cluster-cuss = Chaos, Desaster' (German)" width="100%">
</p>

> *Back to the Future* (1985): So, why don't you **make like a tree** and get out of here.<br>
> *Se7en* (1995): It's probably nothing, but even if it is, it's **no skin off our teeth**.<br>
> *Wonka* (2023): All **tickety-boo**.<br>
> *Fantastic Mr. Fox* (2009): **cluster-cuss** for everybody.

| | *make like a tree* | *no skin off our teeth* | *tickety-boo* | *cluster-cuss* |
| --- | --- | --- | --- | --- |
| Español | largarse (juego de palabras) | no nos afecta | perfecto, de maravilla | desastre (eufemismo) |
| Français | se tirer (blague) | aucune importance pour nous | parfait, nickel | bazar total |
| Deutsch | verschwinden (Wortspiel: leave) | kratzt mich nicht | alles bestens | Chaos, Desaster |
| Italiano | levati dai piedi | non è un problema | tutto a posto | disastro, caos |
| Português (BR) | dar o fora | não faz diferença | tudo em ordem | confusão total |
| 日本語 | 立ち去る(冗談) | 痛くも痒くもない | 順調で申し分ない | 大混乱(婉曲) |
| English only | leave (joke: 'leaf') | doesn't bother me at all | fine, all in order | total mess (rude slang) |

### The context check

A gloss is made once, from the first line a word appears in, and reused everywhere after. That
works for *bunt gasket*. It fails for expressions, because the same words mean different things in
different lines. Before a film's files are written, the model sees each expression in its own line,
with the line before it, and keeps the gloss, fixes it, or drops it. With Spanish (Spain) hints:

| | Line | Without the check | With it |
| --- | --- | --- | --- |
| 0:13:32 | Time's **run out**, Jack. | run out = acabarse | run out = acabarse ✓ |
| 2:03:45 | **Run out** the cannons and hold for my signal. | run out = acabarse ✗ | run out = **sacar** |
| 0:31:13 | What's **got into** him? | got into = pasarle a alguien | got into = **qué le pasa** |
| 2:03:35 | **Get away** from the rail! | get away = escapar ✗ | get away = **apártate** |
| 0:54:32 | So all that's **left is** to climb aboard the Flying Dutchman, | left is = dejar en paz ✗ | *(no hint: it isn't "leave be")* |
| 1:46:06 | a pair of them strapped **to my feet**. | to my feet = ponerse en pie ✗ | *(no hint: literal)* |

In *Dead Man's Chest* it checked 164 expressions in about 30 seconds: it re-glossed 40 and dropped 6.

## Your language

Hints are written in whatever language you set in `native_language`, as a BCP 47 code: `es-ES`,
`es-MX`, `fr-FR`, `pt-BR`, `de-DE`, `ja-JP`, `pl-PL`… Spanish (Spain) ships with a ready-made
glossary of 30,000 entries. For other languages the glossary starts empty and fills up as your
library is processed, so the first films cost a few more model calls (seven for *Dead Man's Chest*).

Cognates are left alone: if the gloss is the same word in your spelling (*decoherence = decoherencia*),
no hint is shown.

### English only

Set `native_language: en` (or `en-US`, `en-GB`) and each hint becomes a short explanation in plain
English, in words a B2 learner knows. It suits learners who'd rather not leave English at all, and
households where people speak different languages.

| Line | `hints-rare` with `native_language: en` |
| --- | --- |
| Something's got Jack **vexed**. | *vexed = annoy, trouble* |
| Haul those **sheets**. | *sheets = rope controlling a sail* |
| Owes me 4 **doubloons**. | *doubloons = old Spanish gold coin* |
| It's funny what a man will do to **forestall** his final judgement. | *forestall = delay or prevent* |
| each wants the chest for **hisself**, don't he? | *hisself = himself (nonstandard)* |
| Get me there first or there'll be the **devil to pay**. | *devil to pay = serious trouble afterwards* |

## Quick start

### 1. Run it with Docker

```yaml
# docker-compose.yml
services:
  subgloss:
    image: ghcr.io/jeffarese/subgloss:latest
    container_name: subgloss
    restart: unless-stopped
    user: "1000:1000"                       # the owner of your media files (Unraid: 99:100)
    environment:
      SUBGLOSS_NATIVE_LANGUAGE: es-ES        # the language of the hints
      SUBGLOSS_LEVELS: rare,advanced,full    # the tracks to write
      SUBGLOSS_LIBRARY: /media/movies,/media/tv
      ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY}
    volumes:
      - ./config:/config                     # settings, glossary, state
      - /path/to/movies:/media/movies        # read-write: the tracks go next to each video
      - /path/to/tv:/media/tv
    ports:
      - "8686:8686"                          # status page and Radarr/Sonarr webhook
```

**On Unraid**, use the template in [`unraid/subgloss.xml`](unraid/subgloss.xml).

### 2. Try one film first

```console
$ docker compose run --rm subgloss try "/media/movies/Pirates of the Caribbean Dead Man's Chest (2006)/Pirates.mkv"

Pirates of the Caribbean Dead Man's Chest (2006)
  source: embedded PGS (OCR) · 1,366 lines · glossary 30,494 entries (+0 new)

  rare         88 hints   subgloss-preview/Pirates.en.hints-rare.srt
  advanced    299 hints   subgloss-preview/Pirates.en.hints-advanced.srt
  full        638 hints   subgloss-preview/Pirates.en.hints-full.srt

  00:02:33  I think it's bad luck for the groom to see the bride before the wedding.
            bride = novia                                        full
            groom = novio                                        full
  00:02:37  Make way. Let me through. What in--?
            make way = abrir paso                                advanced
  00:02:40  Stand your men down at once!
            at once = inmediatamente                             full
  …
```

`try` writes the files to `subgloss-preview/` so you can look first; add `--write` to put them
next to the video. It also takes a plain `.srt`.

### 3. Let it do the library

```sh
docker compose up -d
```

The service processes every video that has no hint tracks yet, then checks again every 6 hours. Its
status page is on [http://localhost:8686](http://localhost:8686). In Plex, open a film's subtitle
menu and pick **English (hints-advanced)**, or whichever level you want.

> [!TIP]
> Plex sees new subtitle files at its next library scan. To see them right away, give subgloss your
> Plex URL and token (`plex.url`, `plex.token`) and it refreshes each folder it writes to.

### 4. New files from Radarr and Sonarr (optional)

In **Radarr** and **Sonarr**: *Settings → Connect → + → Webhook*, URL
`http://subgloss:8686/webhook?token=YOUR_TOKEN`, with *On Import*, *On Upgrade* and *On Rename*
checked, and the same token in `schedule.webhook_token` (or `SUBGLOSS_SCHEDULE__WEBHOOK_TOKEN`), so
nothing else on your network can queue work. New files get their tracks a few minutes after import
(image subtitles are read from the whole file, which takes a while for a 50 GB Blu-ray rip). If Radarr sees
your media under another path, map it in `subgloss.yml`:

```yaml
path_map:
  /movies: /media/movies   # Radarr's path : subgloss's path
  /tv: /media/tv
```

### Without Docker

You need Python 3.11+, ffmpeg and, for image subtitles, tesseract.

```sh
pip install git+https://github.com/jeffarese/subgloss
pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
subgloss init                 # writes a commented subgloss.yml, asking a few questions
subgloss try "Some Film.mkv"
subgloss scan                 # the whole library, once
subgloss serve                # schedule + webhooks + status page
```

## Configuration

Everything has a default; an empty file works. Put `subgloss.yml` in `/config`, or set the same keys
as environment variables (`SUBGLOSS_` + the path in capitals, joined by `__`: `SUBGLOSS_HINTS__COLOR`).

```yaml
library: [/media/movies, /media/tv]
native_language: es-ES             # any BCP 47 code: es-MX, pt-BR, fr-FR, de-DE, ja-JP... or en
levels: [rare, advanced, full]     # write only the levels you want

hints:
  position: top                    # top: own line at the top of the screen | inline: under the dialogue
  color: "#C8C8C8"
  italic: true
  min_seconds: 6                   # a hint stays at least this long
  max_on_screen: 3
  max_per_line: 3
  repeat_after_minutes: 20
  expressions: true                # idioms and phrasal verbs

llm:
  provider: anthropic              # anthropic | openai | command | none
  model: claude-sonnet-5-5
  context_check: expressions       # expressions | off
```

The full reference, including Plex, Unraid and model settings, is in
[docs/configuration.md](docs/configuration.md). After changing colours, position or levels, run
`subgloss rerender`. It rewrites every finished video from the cached subtitles, with no OCR and no
model calls.

## Choosing a model

A model is used for two things: rating and glossing words that aren't in the glossary yet, and the
context check. Everything else runs locally.

| `llm.provider` | For | Setup |
| --- | --- | --- |
| `anthropic` *(default)* | the best glosses | `ANTHROPIC_API_KEY`; default model `claude-sonnet-5-5` |
| `openai` | **Ollama**, LM Studio, OpenRouter, OpenAI… | `base_url: http://ollama:11434/v1`, `model: qwen3:14b` |
| `command` | any CLI, such as the Claude Code CLI | `command: ["claude", "-p", "--output-format", "json"]` |
| `none` | no model at all | only words already in the glossary get hints |

**What it costs.** Each word or expression is glossed once and saved in your glossary, so the cost
falls as the library grows. Building a Spanish glossary for a library of a few hundred films took 31,000 entries, in batches
of 120. By the end, a new film brought only 8 to 55 new words, which is one call. The context check
adds one or two calls per film. With `es-ES`, the bundled glossary means you start at the end of
that curve.

**What gets sent.** Single words with one example line each, and for the context check, a line and
the one before it. Never whole subtitle files, never audio or video.

## How it works

```mermaid
flowchart LR
    V[Video] --> S{English<br>subtitles}
    S -- .srt next to it --> T[Text]
    S -- embedded text track --> T
    S -- embedded image track --> O[OCR<br>pgsrip + tesseract] --> T
    T --> A[spaCy lemmas<br>+ word frequency<br>+ 23k idioms]
    A --> G{In the<br>glossary?}
    G -- no --> L[Model rates and<br>glosses it, once] --> C
    G -- yes --> C[Context check<br>of idioms]
    C --> W[One track per level<br>Movie.en.hints-*.srt]
```

1. **Subtitles.** An English `.srt` next to the video, an embedded text track, or an embedded image
   track (PGS, the usual case for Blu-ray rips), read with OCR. Forced and commentary tracks are skipped,
   and non-SDH is preferred. The text is cached, so re-rendering never repeats this step.
2. **Candidates.** spaCy lemmatises and drops names. [wordfreq](https://github.com/rspeer/wordfreq)
   keeps only words rarer than a threshold, plus archaic forms (*thee*, *aye*, *'tis*). A list of 23,000
   Wiktionary expressions finds idioms and phrasal verbs, with slots for *one's / someone / oneself*.
3. **Glossary.** Each new key gets a level (0 means no hint) and a short gloss from the model, judged
   from one example line. Literal expressions (*come back*) and cognates get 0.
4. **Context check.** Each expression a film will show is checked in its own line, as above.
5. **Render.** One SubRip file per level, next to the video: the original cues plus a hint track at the
   top (`{\an8}`), timed and stacked so hints never cover the dialogue.

Upgrades are handled: when Radarr replaces `Movie.720p.mkv` with `Movie.1080p.mkv`, the new file gets
its tracks and the old file's tracks are removed.

## Players

Every player that reads SubRip shows the hints. Showing them **at the top** depends on the player
honouring the `{\an8}` position tag, which mpv and VLC do; other players, including the various
Plex apps, vary. If your player puts the hints over the dialogue, set
`hints.position: inline` and run `subgloss rerender`; the hints then appear under each line instead.
Please [open an issue](https://github.com/jeffarese/subgloss/issues) to say which clients work for you.
We'll keep a list here.

## Commands

| | |
| --- | --- |
| `subgloss init` | write a commented `subgloss.yml`, asking a few questions |
| `subgloss try FILE` | one video or `.srt`, with a preview in the terminal |
| `subgloss scan [PATH…]` | every video without tracks; failures are retried once a day, `--retry` retries them now and looks again at videos with no English subtitles |
| `subgloss serve` | scheduled scans, Radarr/Sonarr webhook, status page |
| `subgloss rerender [PATH…]` | rewrite finished videos with the current settings |
| `subgloss vocab FILE` | a film's vocabulary list as TSV, ready to import into Anki |
| `subgloss status` | counts |

## Limits

- **Words are glossed by their first context.** The context check covers expressions; a single
  word with two senses keeps the sense of the line it was first met in (*douse the lamps* vs *douse
  canvas*).
- **OCR is very good on Blu-ray subtitles, not perfect.** A stray *waS* or *Pear/?* now and then is
  left as it is.
- **Films with no English subtitle at all are skipped.** Speech-to-text for those is on the roadmap.

## Roadmap

- Speech-to-text (Whisper) for videos without English subtitles
- A list of words you already know, so they never get a hint
- More bundled glossaries: contributions of `data/glossaries/<lang>.json.gz` are welcome
- A Bazarr post-processing hook
- Other languages to learn, not only English

## Contributing

```sh
git clone https://github.com/jeffarese/subgloss && cd subgloss
uv venv && uv pip install -e ".[dev]" "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
uv run pytest
```

## Credits and license

Code: [MIT](LICENSE). The idiom list comes from [Wiktionary](https://en.wiktionary.org/) through
[kaikki.org](https://kaikki.org/) (CC BY-SA 4.0); word frequencies from
[wordfreq](https://github.com/rspeer/wordfreq); lemmas from [spaCy](https://spacy.io/); OCR by
[pgsrip](https://github.com/ratoaq2/pgsrip) and [Tesseract](https://github.com/tesseract-ocr/tesseract).
Details in [DATA_LICENSES.md](DATA_LICENSES.md).

subgloss is not affiliated with Plex, Jellyfin, Emby or any film studio. The film lines quoted above
are short excerpts used to show what the tool does.
