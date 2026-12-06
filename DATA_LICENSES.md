# Data licenses

The code is MIT-licensed (see `LICENSE`). Some data files and one image have their own terms.

## `src/subgloss/data/idioms.en.txt.gz`

About 23,000 English multi-word entries (idioms, phrasal verbs, set phrases) taken
from [Wiktionary](https://en.wiktionary.org/) through the machine-readable extracts at
[kaikki.org](https://kaikki.org/dictionary/English/) (Tatu Ylonen, *Wiktextract*, LREC 2022).
Only the headwords are kept.

Wiktionary content is available under the
[Creative Commons Attribution-ShareAlike 4.0 license](https://creativecommons.org/licenses/by-sa/4.0/)
(and the GFDL). This file is distributed under CC BY-SA 4.0: if you share a modified
version of it, share it under the same license and keep this attribution.

## `src/subgloss/data/glossaries/*.json.gz`

Seed glossaries: for each English word or expression, a difficulty level and a short
gloss in the viewer's language. They were generated with Claude for this project and
are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Their
keys include Wiktionary headwords (see above).

## Word frequencies

Frequencies come from the [wordfreq](https://github.com/rspeer/wordfreq) package,
installed as a dependency (code Apache 2.0, data CC BY-SA 4.0). No wordfreq data is
copied into this repository.

## `docs/images/hero.gif` and `docs/images/films-*.jpg`

The pictures are single frames of the films they name, shown with subtitles to illustrate
what subgloss does: *Pirates of the Caribbean: Dead Man's Chest* (© Disney) in the hero,
and in the grids *Frankenstein*, *The Grand Budapest Hotel*, *Poor Things*, *The Last Voyage
of the Demeter*, *Sinners*, *Killers of the Flower Moon*, *The Irishman*, *Hamilton*, *Back to
the Future*, *Se7en*, *Wonka* and *Fantastic Mr. Fox*, each © its studio. They are not covered by
this repository's licenses. The subtitle text drawn on them is the films' dialogue and
subgloss's own output.
