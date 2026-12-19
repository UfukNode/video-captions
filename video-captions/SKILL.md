---
name: video-captions
description: "Burns captions into a video the user uploads, in twelve modern styles (frosted glass pill, classic yellow, Hormozi-style bold capitals, MrBeast-like comic, word chip, highlighter, TikTok box, minimal, serif, neon, one-word impact, TV subtitle bar): short karaoke lines under the speaker's chin, never on the face, or in the middle, or subtitles of one or two rows at the bottom or the top, moved where text is already on screen. Also makes transcripts from a video, a sound file, existing subtitles or a YouTube link: clean text, timed text, SRT and VTT, translations, YouTube chapters. Turkish, English and more. Use it whenever a video, sound file or video link comes with captions, subtitles, SRT, transcript, transcribe, what does he say, caption style, translate, chapters, altyazı, alt yazı, altyazı ekle/bas/koy, altyazı stili, transkript çıkar, deşifre, yazıya dök, ne diyor, videoya yazı, çene altı, en alta, üste al, tek satır, İngilizce altyazı, Hormozi/MrBeast tarzı, even for just 'altyazı' with a video."
---

# Video captions

Turns a talking video into a finished, captioned MP4. On a short talking-head clip the captions sit on the collar
just under the speaker's chin, one short line at a time, with the words lighting up as they are spoken; they never
cover the face. Long videos, podcasts and screen recordings get normal subtitles at the bottom, inside the apps'
safe area, or at the top where the bottom is taken. Twelve styles cover the looks people use on Reels, TikTok,
Shorts and YouTube. It also makes transcripts on their own (from a video, a sound file, subtitles that already exist
or a link): clean text, the same with times, SRT and WebVTT, translations and YouTube chapters. The sound is copied
untouched.

The people using this are video creators, not programmers. Talk to them in their language, in plain words: what
you are doing, how long it takes, what you guessed. Never show commands, flags or file paths unless they ask.

## The scripts

Everything runs through one script in this skill's folder (the folder this SKILL.md was read from; in claude.ai
usually `/mnt/skills/user/video-captions`):

```bash
S=/mnt/skills/user/video-captions/scripts/captions.py   # adjust to this skill's real folder
python3 $S setup                      # check/install tools, download the speech model; last line READY or NOT READY
python3 $S styles [VIDEO]             # numbered sheet of the 12 styles (on the user's own video when given)
python3 $S scan VIDEO                 # what kind of video, which placement and style, how long it will take
python3 $S transcribe VIDEO [--lang tr] [--prompt "names, terms"]
python3 $S import FILE [--video VIDEO]    # subtitles or a transcript with times that already exist, no speech model
python3 $S fetch URL [--lang en]      # a link's own subtitles (imported), or its sound to transcribe
python3 $S measure VIDEO              # track the chin (only for chin captions)
python3 $S render VIDEO [options]     # burn in, write SRT + VTT + transcript, check the result
python3 $S srt VIDEO [--translation en]   # only the subtitle files and the transcript, no video
python3 $S mux VIDEO                  # subtitles as switchable tracks in the MP4, no re-encode
python3 $S chapters VIDEO --file DRAFT    # check YouTube chapters and write them out
```

Each video gets a work folder (claude.ai: `/home/claude/captions-work/<name>/`) with `transcript.txt`, `lines.txt`
(the captions you edit), `lines_<lang>.txt` (translations), `words.json`, `chin.json`, `scan.json`, `scan.png`,
`plan.json` and `check.png`. Finished files go to `/mnt/user-data/outputs/` in claude.ai, or next to the video
elsewhere: `<name>_captioned.mp4`, `<name>_subtitles.srt` and `.vtt`, `<name>_transcript.txt` (paragraphs) and
`<name>_transcript_timed.txt` (each paragraph with its time). VIDEO can also be a sound file, and for `srt` and
`chapters` the subtitle or transcript file that was imported.

Steps that take longer than a minute (setup the first time, transcribe, measure, render) run in the background, so
a tool timeout can't kill them. Poll the log until a final line appears:

```bash
cd /home/claude && nohup python3 $S transcribe "$V" --lang tr > tr.log 2>&1 &
for i in $(seq 1 30); do grep -qE '^(done in|ERROR|READY|NOT READY|OUTPUT|finished|NOT FINISHED)' tr.log && break; sleep 8; done; tail -25 tr.log
```

If a step stops without its final line, or prints `NOT FINISHED`, run the same command again: transcribe carries on
from its saved words and a long render from its finished parts.

## When the skill comes as an attachment

Sometimes the user attaches this skill's zip to the chat instead of installing it, with a word like "kur",
"yükle", "install" or "set it up". Then:

1. Unzip it into `/home/claude/skills/` and run the scripts from `/home/claude/skills/video-captions/scripts/`.
2. Start `setup` in the background at once. It installs the packages and downloads the speech model, so the first
   video doesn't wait for that. Don't make a test clip: setup's `READY` is the check.
3. Copy the zip to `/mnt/user-data/outputs/video-captions.skill`. claude.ai shows it as a card, and where the
   account allows it the user can save the skill from there, so later chats don't need the zip.
4. While setup runs, make the style sheet: `python3 $S styles --lang <the user's language>`. It writes
   `caption-styles.png` to the outputs, numbered 1-12.
5. When setup prints `READY`, answer in a few short sentences in the user's language: it's ready; here are the
   styles (the sheet), they can name a number or a style with the video or leave it to you; videos up to 30 MB
   (claude.ai's upload limit), and for a long video the sound file is enough for subtitle files; they can save the
   skill from the card.

If a video is attached too, go straight on with the workflow below. When the user sends a video later in the same
chat, check that the unzipped folder is still there; if the sandbox was reset, unzip the attachment again
(`/mnt/user-data/uploads/`) and run setup again.

## What the user wants

- Captions on the video, the usual case (also just "altyazı" with a video): the workflow below.
- Only the text ("transkript çıkar", "deşifre et", "yazıya dök", "ne diyor", "transcribe this"): "Transcripts".
- Only subtitle files for an editor ("SRT ver", "Premiere'e atacağım"): steps 1-4, then `srt` instead of render.
- A link instead of a file (YouTube, X, Instagram, ...): "Links".

## Workflow

### 1. Find the video and start setup

In claude.ai, uploads are in `/mnt/user-data/uploads/`. Elsewhere, use the path the user gave. If several videos
are attached and it isn't clear which one, ask. If they all need captions, do them one after another.

Run `setup` (in the background) right away. If its last line is `NOT READY`, read why:
- `[BLOCKED]`: the chat's sandbox has no internet, so neither the packages nor the speech model can be downloaded.
  Tell the user, in their language, the one-time fix the message gives and stop: Settings → Capabilities → turn on
  "Use the internet while making files" (on some accounts "Allow network egress"); the default level is enough.
  Then they try again in a new chat. Don't try other model sources.
- anything else: see `references/troubleshooting.md`.

### 2. Scan

`python3 $S scan VIDEO` takes seconds. Its last line, `SCAN kind=... mode=... style=...`, says what the video is:

- `talking-head`: chin captions, `glass` unless the user asked for another style.
- `long-video` (over 3 minutes), `no-face` (screen recording, B-roll), `several-people` (podcast, interview):
  subtitles at the bottom, `classic`. For long videos also read `references/long-videos.md`: chapters, the 30 MB
  limit, translations.
- `sound-only` (an M4A/MP3/WAV): subtitle files and the transcript, no video. See `references/long-videos.md`.

Then look at `scan.png` (open it as an image): frames from across the video, with the line bottom subtitles stand on
(yellow) and the line top subtitles hang from (cyan). Where the captions go is yours to judge from it, and the
user's to change at any time:
- Text already on screen at the bottom (burned-in captions, a lower third, a ticker, a chart's labels), or something
  that matters there (a product, hands showing something): subtitles at the top, for the whole video
  (`--mode top`) or only for those stretches (`--place 0:12-0:31=top`).
- No face, but the user wants the punchy short-line look (`bold`, `beast`, `impact` over B-roll or a screen
  recording): `--mode middle`.
- Captions already burned in where yours would go: see `references/troubleshooting.md`, "Placement problems".

Tell the user in one sentence what you'll make and how long it takes, from scan's time line, e.g. "Altyazıları
çenenin altına koyuyorum, yaklaşık 3 dakika sürer." Say where you put the captions if you moved them, and why. If
scan warns that the result must be made smaller to stay under the download limit, say so.

### 3. Transcribe

`python3 $S transcribe VIDEO --lang tr`. Pass `--lang` when you know the language: the user writes Turkish and
nothing suggests otherwise → `tr`. Leave it out when unsure and it is detected. Put names and terms the user
mentioned, or that you can see in the request, into `--prompt "Bitcoin, Arkham, Claude"`. Whisper then spells
them right more often.

For chin captions, start `measure` in the background as soon as transcribe has started. It only needs the picture.

### 4. Fix the captions (the step that makes it good)

Read `transcript.txt`, `lines.txt` and the "unsure" words the transcribe log listed. Then rewrite `lines.txt`.
Whisper gets most words right but not names, loanwords, numbers or punctuation, and a viewer notices every
mistake. Follow `references/transcript-fixing.md`. The essentials:

- Keep exactly what was said, in the spoken order. Don't paraphrase, shorten or "improve" the speaker. Timings come
  from matching your words back to the speech, so invented or reordered words land at the wrong time.
- Fix misheard words from context: names, brands, crypto/finance terms, English loanwords. Fix Turkish spelling
  (hâlâ, 2024'ten, Bitcoin'in, -de/-da and "mi" written correctly), numbers ("42 bin dolar", "%20") and punctuation.
- Drop fillers (ııı, eee) and stutters; drop a false start the speaker restarts.
- One caption row = one short phrase of 2-4 words, about 12-24 characters. Break at natural phrase boundaries.
  Don't end a row with "ve/ama/bir/bu/çok" and don't start one with "de/da/mi/ki/için/gibi". Keep a number with its
  unit and a first name with the surname. A blank row ends a sentence.
- For `bold`, `serif` and `impact`, mark the one or two words per sentence that carry the point with asterisks,
  `*42 bin dolar*`: they get the style's key-word colour. Other styles ignore the marks.
- If a word stays doubtful after thinking it through, make the best guess and list it for the user at the end.
  Don't stop to ask.

### 5. Choose the style

Use what the user asked for; `references/styles.md` maps their words to styles (Turkish and English, creator
looks like "Hormozi tarzı", numbers from the sheet). If they said nothing, don't ask: use scan's choice and mention
the other styles when you deliver. If they ask what styles there are, or can't decide, make the sheet on their own
video, `python3 $S styles VIDEO` (after transcribe it shows one of their own lines under their chin), send it and
let them pick a number.

| The user says | Options |
|---|---|
| nothing special, "add captions", "altyazı ekle", "çene altına" | defaults (`--mode auto --style auto`) |
| a style name, a number from the sheet, a look ("Hormozi tarzı", "neon", "minimal") | `--style NAME` (see styles.md) |
| a colour ("kırmızı olsun", "make it green", "#FF3366") | `--color red` / `--color green` / `--color "#FF3366"` |
| "at the bottom", "normal subtitles", "en alta koy", "alta al", "kurallara uygun" | `--mode bottom` |
| "at the top", "üste al", "yukarıda olsun" | `--mode top` (subtitles hanging from the top safe line) |
| "in the middle", "ortaya koy", "ekranın ortasında" | `--mode middle` (short lines at mid-height; over a face it covers the face, and the report says so) |
| "move it up between 0:10 and 0:25", "şu kısımda yukarı al", "orada yazı var" | `--place 0:10-0:25=top` (also `=middle`, `=bottom`; several with commas; `1:02-end=top`) |
| "under the chin" for a long or no-face video | `--mode chin` |
| "one row", "tek satır olsun", "iki satır olmasın" | `--rows 1` (bottom/top and the SRT: every subtitle one row) |
| "shorter/longer rows", "satırlar daha kısa/uzun" | `--cpl 32` / `--cpl 50` (characters a row; default from the frame, 42 in 16:9; a long row may make the text smaller to fit) |
| "for an ad", "sponsored", "reklam için" (bottom) | add `--safe ads` (keeps the bottom 35% clear instead of 21%) |
| "no word highlighting", "karaoke olmasın", "kelimeler yanmasın" | `--karaoke off` (`on` to force it) |
| "bigger/smaller text", "daha büyük/küçük yazı" | `--size 1.15` / `--size 0.9` |
| "a bit lower/higher", "biraz aşağı/yukarı" | `--shift 30` / `--shift -20` (under the chin this changes the gap to the jaw and never goes onto the face) |
| their own font file attached | `--font /mnt/user-data/uploads/Font.ttf` |
| "best quality", "en kaliteli", big downloads worked before | `--max-mb 0` (no file size cap) |
| "show me first", "önce bir bakayım" | `--preview` (10 s from the first caption; it takes seconds) |
| "English subtitles", "translate", "İngilizce altyazı" | write `lines_en.txt`, then `--translation en` (below) |
| "both languages", "Türkçe ve İngilizce birlikte", "iki dilli" | write `lines_en.txt`, then `--bilingual en` |

### 6. Render

`python3 $S render VIDEO [options]`. In claude.ai the file is kept under 29 MB, because files above the platform's
30 MB limit may not download; a long video then goes out at 720p or 540p (scan says so in advance). Videos over 3
minutes render in 1-minute parts and use a faster encoder preset.

### 7. Check before you deliver

The render prints a report. Read it:
- `jaw-to-caption gap ... on the face 0`: under the chin it must say 0. The minimum gap is normally 15-25 px.
- `PROBLEM:` lines: fix them (usually a row too long: split it in `lines.txt`) and render again.
- `placements: ... above/tight`: some lines had no room under the chin, e.g. close-ups. Mention it.
- `fast cues: ...` is information: speech sets the pace; shorten words only if the user asks.
- `over the face: ...`: captions placed at the top, the middle or the bottom overlap the face (the chin track
  measures it when there is one). Tell the user, or choose a place clear of the face.
- `... subtitles stay on screen under 5/6 s` (from `srt`): the speech is too quick for one short row there. Say
  so when the user asked for one row; two rows, or longer rows (`--cpl`), give each subtitle its time.

Then look at `check.png` (open it as an image). It shows frames from the finished video at the tightest moments,
cropped around the caption at half size. Check that no caption sits on the mouth or chin, the text is inside its
box, words don't touch, and nothing is cut at the edges. If something looks wrong, fix it and render again.

### 8. Deliver

Share the MP4, the SRT and the transcript (in claude.ai, the files in `/mnt/user-data/outputs/`). Write a short
message in the user's language:
- what you made, e.g. "Altyazılı video hazır: yazılar çenenin altında, her kelime söylendiği an yanıyor."
- the words or names you guessed, with their time, so they can check them.
- one line on changes: another style (a number from the sheet), a colour, the bottom placement, bigger text, a fix
  to a word, or a translation.

## Translation

Subtitles in another language over the original speech: write `lines_<lang>.txt` (e.g. `lines_en.txt`) in the work
folder with exactly one block per sentence block of `lines.txt`, in the same order. Translate each sentence
naturally and concisely, the way a subtitler would; short rows, the same blank-row structure. The script spreads each
block's rows over that sentence's speech; translated rows show whole, without word lighting. Then:

- `render --translation en`: burned-in English, `<name>_captioned_en.mp4` plus `<name>_subtitles_en.srt`.
- `render --bilingual en`: the original on top and the translation under it, smaller and lighter, at the bottom.
- `srt --translation en`: only the subtitle files (the usual choice for a long video or a sound file).
- `mux`: the original and every `lines_<lang>.txt` as switchable subtitle tracks in one MP4, no re-encode.

For "both Turkish and English" as two separate videos, render twice.

## Transcripts

When the user wants the text rather than captions on the video:

1. The source: a video or sound file → `transcribe` (scan and measure aren't needed); subtitles they already have
   (an SRT or VTT file, or YouTube's transcript pasted into the chat: save it as a .txt file) → `import FILE`;
   a link → "Links" below.
2. Fix the text as in step 4. On a long recording don't rewrite `lines.txt` top to bottom: fix the misheard names
   and terms all through it, add the sentence ends that Whisper or automatic captions left out (a blank row ends a
   sentence), and drop notes like "[Music]" that slipped through.
3. `python3 $S srt VIDEO` (the video, the sound file, or the imported file) writes `<name>_transcript.txt` (in
   paragraphs), `<name>_transcript_timed.txt` (each paragraph with its time, [1:23]) and the SRT and VTT.
4. Deliver the files; if the text is short (a few hundred words), paste it into the reply too. Offer what usually
   comes next: a summary, YouTube chapters (`references/long-videos.md`), a translation (write `lines_<lang>.txt`,
   then `srt VIDEO --translation <lang>` writes the translated transcript and subtitles), or captions on the video.

Who speaks is not detected. With several speakers, add names where the speaker changes if the user wants them.

## Links (YouTube and others)

`python3 $S fetch URL` gets the video's own subtitles (uploaded ones first, then the automatic ones in the video's
language; `--lang tr` asks for another) and imports them; its last line, `SOURCE <file>`, is the VIDEO for the next
commands. A video without subtitles gets its sound downloaded (`AUDIO <file>`): transcribe that. `--audio` takes the
sound even when there are subtitles, for a better transcript than automatic captions.

- Only for videos the user owns or may use (their own, with permission, under an open licence). Never download a
  video to upload it somewhere again.
- A chat's sandbox usually can't reach video sites: fetch then prints `[BLOCKED]` and what the user can do. Ask them
  to attach the video or only its sound, or to open the video on YouTube, click "Show transcript" under the
  description, select all of it, copy it and paste it into the chat. Save the paste as a .txt file and `import` it.
  On a computer (Claude Code) links work directly.

## Without the speech model

If setup can't download the speech model (`[BLOCKED]`; ChatGPT's sandbox, for one, reaches only package registries),
everything except speech to text still works: `import` subtitles or a transcript with times, then `srt`, `render`,
translations and chapters as usual (imported subtitles light up whole, not word by word). Some chat apps transcribe
an attached sound file themselves; that text has no times, so it makes a transcript but not subtitles. In ChatGPT,
uploads are in `/mnt/data` and the finished files go next to them.

## Changes after delivery

Don't transcribe again. The work folder keeps everything:
- a word or line fix: edit `lines.txt`, render again.
- another placement, style, colour or row count: render again with the new options (`--mode`, `--place`,
  `--rows`). Outputs with another style get its name in the file name; pass `--suffix _v2` to keep a version when
  the user wants to compare.
- the sandbox was reset (files gone): start from step 1.

## When things go wrong

`references/troubleshooting.md` covers: blocked internet, uploads too big for the chat, long videos and time
limits, no face or several faces, HDR and rotated phone videos, no speech or music, wrong language detection,
style problems. `references/rules.md` explains the placement rules, safe areas and subtitle norms; read it when the
user asks why something is placed where it is, or wants a change the options don't cover.
