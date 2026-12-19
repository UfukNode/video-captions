# Fixing the transcript and writing the caption lines

`lines.txt` is what viewers read. Whisper's text is a draft. Your job is to make it exactly what the speaker said,
spelled correctly and broken into readable phrases, without changing the speaker's words.

## Contents
1. What not to change
2. Misheard words: how to spot and fix them
3. Turkish spelling that captions get wrong
4. Numbers, money, percentages, dates
5. Fillers, stutters, restarts
6. Breaking into caption rows
7. Translations (lines_XX.txt)

Imported subtitles (`import`, `fetch`) go through the same step. YouTube's automatic captions are lowercase and
have no punctuation: their sentences are cut at pauses, so join or split the blocks of `lines.txt` where the
sentences really end.

## 1. What not to change

- Word order and wording. Captions are verbatim (clean verbatim: fillers out, everything else in). Don't summarise,
  don't make sentences "better", don't swap words for synonyms. The script finds each word's time by matching your
  text to the spoken words. A paraphrase or a reordering puts lines at the wrong moments.
- Dialect, slang and informal grammar stay as spoken ("napıyoruz", "bi' bakalım" may be normalised to "ne
  yapıyoruz" / "bir bakalım" only if the speaker clearly says the full form).
- Profanity stays as spoken unless the user asks for it to be masked.

## 2. Misheard words: how to spot and fix them

Signs of a mishearing: the word doesn't fit the sentence, it is a common word where a name would make sense, or the
transcribe log listed it as unsure (probability under 0.5). Context, the user's message, the video's topic and the
names in `--prompt` usually settle it.

Real examples from Turkish finance/crypto/tech videos:

| Whisper wrote | Was said | Why it was clear |
|---|---|---|
| Cloud | Claude | an AI company was the topic |
| arkamdan girdim baktım | Arkham'dan girdim baktım | Arkham is a blockchain explorer; "girdim baktım" = looked it up |
| fat haberler / pat haberler | fake haberler | "pompalanan ... haberler": fake news; low probability |
| Martin Sikrel | Martin Shkreli | the person's real name |
| yanlış anlaşma | yanlış anlaşılma | "bunun bir yanlış anlaşılma olduğunu düşünüyorum" |
| kaygı ediyorum | kaygı diyorum | "buna kaygı diyorum" |
| Quantum | kuantum | a Turkish speaker using the Turkish word |

Names of people, companies, coins and products are the most common errors. When the spelling of a real name
matters and you aren't sure, use the form the user wrote, or the official spelling you know. If it stays doubtful,
keep your best guess and list it in the delivery message ("0:38 'fake haberler' olarak yazdım, emin değilim").

## 3. Turkish spelling that captions get wrong

- Apostrophe before a suffix on a proper noun, abbreviation or number: Bitcoin'in, OpenAI'ın, Claude'un, Nvidia'nın,
  ABD'de, 2024'ten, 42'den, %20'si. The suffix follows the pronunciation: 2024 = "yirmi dört" → 2024'ten; 1990 =
  "doksan" → 1990'da.
- "de/da" as a conjunction ("also, too") is a separate word: "ben de", "o da geldi". As a locative suffix it is
  attached: "evde", "piyasada". "ki" as a conjunction is separate ("diyor ki"); "-ki" as a suffix is attached
  ("evdeki", "yarınki", "şu anki").
- The question particle is separate and follows vowel harmony: "geliyor mu", "hazır mısınız", "doğru mu?".
- Circumflex where it changes meaning: hâlâ (still) vs hala (aunt), kâr (profit) vs kar (snow). Where it
  doesn't (zekâ/zeka, dükkân/dükkan), follow the user's own spelling and keep one form through the video.
- Capitals: sentence starts and proper nouns; "İ/i" and "I/ı" are different letters (İstanbul, Irak).
- Common Whisper slips: "-den beri ki" → "-den beri", "aşağıya inmek" fine as spoken, "herkez" → "herkes",
  "birşey" → "bir şey", "herşey" → "her şey", "yada" → "ya da", "birkaç" (one word), "pekçok" → "pek çok".
- Loanwords Turkish speakers use as English stay in English spelling: fake, pump, short, long, ETF, CEO, AI.

## 4. Numbers, money, percentages, dates

Short social captions read best with digits:
- Use digits for prices, statistics, years, dates and anything 10 or above: "42 bin dolar", "39 bin", "3 yıl",
  "Şubat 2024", "%20", "1,5 milyar". Keep "bin/milyon/milyar" as words, the way they're spoken.
- One to nine as ordinary words in a phrase may stay words: "iki kat", "üç gün". A statistic gets digits: "2'ye düştü"
  or "ikiye düştü"; both are fine, so keep one style throughout the video.
- Percent sign goes before the number in Turkish: %20 (yüzde yirmi).
- Decimal comma, thousands as words or with a period: 1,5 / 40 bin / 40.000.
- Times with a period: 00.30.

## 5. Fillers, stutters, restarts

- Drop pure fillers: ıı, ııı, eee, hmm. Keep "yani", "hani", "işte", "arkadaşlar" when they carry meaning or tone,
  which is most of the time.
- Stutters: "bir bir" → "bir", "bu bu" → "bu".
- A false start the speaker abandons: keep only the restart. "Ben dün şey— Ben dün borsaya baktım" → "Ben dün
  borsaya baktım". If the restart says something different, keep both parts.

## 6. Breaking into caption rows

Under the chin one row shows at a time, so each row must read as a unit:

- 2-4 words, about 12-24 characters. A row may run to ~26 characters if breaking would split a unit. The script
  splits anything wider than the pill.
- Break after punctuation and at the speaker's pauses; a comma or a breath is the natural place.
- Don't end a row with a word that leans forward: ve, veya, ya da, ama, fakat, çünkü, ile, bir, bu, şu, o, her, çok,
  en, daha, hiç.
- Don't start a row with a word that leans back: de/da, ki, mi/mı/mu/mü, gibi, için, kadar, göre, rağmen, beri,
  değil.
- Keep together: number + unit ("42 bin dolar"), first name + surname, an adjective + its noun, a verb + its
  negation or auxiliary ("hatırlamıyorum", "gelmiş olabilir").
- Avoid one-word rows unless it is the whole sentence ("Peki?") or a strong single word.
- A blank row ends a sentence. Put each sentence's end punctuation on its last row.

Good:
```
Bitcoin 42 bin dolar
seviyesini gördü.
```
Bad (splits the number and leaves a lone verb):
```
Bitcoin 42
bin dolar seviyesini
gördü.
```

In bottom placement the script joins a sentence's rows into subtitles of up to two rows itself. The same
`lines.txt` serves both placements, so you don't need to rewrite it when the user switches.

## 7. Translations (lines_XX.txt)

For subtitles in another language over the original speech:
- One block per sentence block of `lines.txt`, same count, same order. The script checks the count and refuses a
  mismatch.
- Translate the meaning naturally and concisely, the way a professional subtitler would. Don't follow the source
  word order. Drop vocatives like "arkadaşlar" when the target language wouldn't say them ("guys" now and then is
  fine).
- Rows of 2-5 words, about 26 characters at most, broken at phrase boundaries.
- Keep names, numbers and terms exact; convert number formats to the target language ("42 bin dolar" → "$42K" or
  "$42,000"; "%20" → "20%").
