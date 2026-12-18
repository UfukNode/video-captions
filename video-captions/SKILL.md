---
name: video-captions
description: "Burns clean, readable captions into a video the user uploads. It transcribes the speech (Turkish, English and other languages), corrects the transcript, and shows one short karaoke line at a time just under the speaker's chin, so it never covers the face. On request it places rule-based subtitles at the bottom, inside the Reels/TikTok/Shorts safe area. It also writes an SRT and the plain transcript, and can show a translation over the original speech. Use this skill whenever a video (mp4, mov, reel, short, talking-head clip) is attached or mentioned together with any of: captions, subtitles, add captions, burn in subtitles, SRT, transcript, translate the subtitles, altyazı, alt yazı, altyazı ekle/bas/yap/koy, transkript, deşifre, yazıya dök, videoya yazı ekle, çene altı, en alta, İngilizce altyazı. Use it even when the user only drops a video and says 'captions', 'altyazı' or 'şuna yazı ekle'."
---

# Video captions

Turns a talking video into a finished, captioned MP4. The captions are burned in, one short line at a time,
sitting on the collar just under the speaker's chin. The words light up as they are spoken. Also writes an SRT
file and the plain transcript. The look is a dark frosted-glass pill with white Inter text, and the speaker's face
is never covered. The user's sound and picture are otherwise left alone: the audio is copied untouched.

The people using this are video creators, not programmers. Talk to them in their language, in plain words: what you are doing, how long it takes, what you guessed. Never show commands, flags or file paths
unless they ask.

## The scripts

Everything runs through one script in this skill's folder (the folder this SKILL.md was read from; in claude.ai
usually `/mnt/skills/user/video-captions`):

```bash
S=/mnt/skills/user/video-captions/scripts/captions.py   # adjust to this skill's real folder
python3 $S setup                      # check/install tools, download the speech model; last line READY or NOT READY
python3 $S transcribe VIDEO [--lang tr] [--prompt "names, terms"]
python3 $S measure VIDEO              # track the chin
python3 $S render VIDEO [options]     # burn in, write SRT + transcript, check the result
python3 $S srt VIDEO                  # only the SRT and the transcript, no video
```

Each video gets a work folder (claude.ai: `/home/claude/captions-work/<name>/`) holding `transcript.txt`,
`lines.txt` (the captions you edit), `words.json`, `chin.json`, `plan.json` and `check.png`. Finished files go
to `/mnt/user-data/outputs/` in claude.ai, or next to the video elsewhere: `<name>_captioned.mp4`,
`<name>_subtitles.srt` and `<name>_transcript.txt`.

Steps that take longer than a minute (setup the first time, transcribe, render) should run in the background,
so a tool timeout can't kill them. Poll the log until a final line appears:

```bash
cd /home/claude && nohup python3 $S transcribe "$V" --lang tr > tr.log 2>&1 &
for i in $(seq 1 30); do grep -qE '^(done in|ERROR|READY|NOT READY|OUTPUT|finished)' tr.log && break; sleep 8; done; tail -25 tr.log
```

Rough times on the claude.ai sandbox's 4 cores: setup 1-3 minutes once per chat (it downloads an 800 MB speech
model from github.com). Transcribing takes about as long as the video. Rendering takes about 1.2 times the video at 60 fps, 0.7
times at 30 fps. Tell the user the estimate when you start, e.g. "about 4-5 minutes".

## When the skill comes as an attachment

Sometimes the user attaches this skill's zip to the chat instead of installing it, with a word like "kur",
"yükle", "install" or "set it up". Then:

1. Unzip it into `/home/claude/skills/` and run the scripts from `/home/claude/skills/video-captions/scripts/`.
2. Start `setup` in the background at once. It installs the packages and downloads the speech model, so the first
   video doesn't wait for that. Don't make a test clip: setup's `READY` is the check.
3. Copy the zip to `/mnt/user-data/outputs/video-captions.skill`. claude.ai shows it as a card, and where the
   account allows it the user can save the skill from there, so later chats don't need the zip.
4. When setup prints `READY`, answer in one or two short sentences in the user's language: it's ready, they can
   send a video (under 30 MB, claude.ai's upload limit), and they can save the skill from the card.

If a video is attached too, go straight on with the workflow below. When the user sends a video later in the same
chat, check that the unzipped folder is still there; if the sandbox was reset, unzip the attachment again
(`/mnt/user-data/uploads/`) and run setup again.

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

### 2. Transcribe

`python3 $S transcribe VIDEO --lang tr`. Pass `--lang` when you know the language: the user writes Turkish and
nothing suggests otherwise → `tr`. Leave it out when unsure and it is detected. Put names and terms the user
mentioned, or that you can see in the request, into `--prompt "Bitcoin, Arkham, Claude"`. Whisper then spells
them right more often.

As soon as transcribe has started, also start `measure` in the background for chin mode. It only needs the
picture.

### 3. Fix the captions (the step that makes it good)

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
- If a word stays doubtful after thinking it through, make the best guess and list it for the user at the end.
  Don't stop to ask.

### 4. Render

`python3 $S render VIDEO` with options from the request:

| The user says | Options |
|---|---|
| nothing special, "add captions", "altyazı ekle", "çene altına" | defaults: `--mode chin --style glass`, karaoke on |
| "at the bottom", "normal subtitles", "en alta koy", "alta al", "kurallara uygun" | `--mode bottom` (2 rows max, 42 characters a row in 16:9, safe area) |
| "for an ad", "sponsored", "reklam için" (bottom mode) | add `--safe ads` (keeps the bottom 35% clear instead of 21%) |
| "yellow", "classic", "no box", "sarı", "klasik", "CapCut gibi" | `--style classic` (white bold text, black outline, the spoken word in yellow) |
| "no word highlighting", "karaoke olmasın", "kelimeler yanmasın" | `--karaoke off` |
| "bigger/smaller text", "daha büyük/küçük yazı" | `--size 1.15` / `--size 0.9` |
| "a bit lower/higher", "biraz aşağı/yukarı" | `--shift 30` / `--shift -20` (under the chin this changes the gap to the jaw and never goes onto the face) |
| "best quality", "en kaliteli", the download worked before at a bigger size | `--max-mb 0` (no file size cap) |
| "English subtitles", "translate", "İngilizce altyazı" | write `lines_en.txt`, then `--translation en` (see below) |

In claude.ai the file is kept under 29 MB by default, because files above the platform's 30 MB limit may not
download. Long videos get a lower bitrate. Mention it if the video is over ~2 minutes.

**Translation** (e.g. English subtitles over Turkish speech): write `lines_en.txt` in the work folder with
exactly one block per sentence block of `lines.txt`, in the same order. Translate each sentence naturally and
concisely, the way a subtitler would. Short rows, same blank-row structure. The script spreads each block's rows
over that sentence's speech; translated rows show whole, without word lighting. Render with
`--translation en`. The output is `<name>_captioned_en.mp4` plus `<name>_subtitles_en.srt`. For "both Turkish and
English" render twice.

### 5. Check before you deliver

The render prints a report. Read it:
- `jaw-to-caption gap ... on the face 0`: under the chin it must say 0. The minimum gap is normally 15-25 px.
- `PROBLEM:` lines: fix them (usually a row too long: split it in `lines.txt`) and render again.
- `placements: ... above/tight`: some lines had no room under the chin, e.g. close-ups. Mention it.

Then look at `check.png` (open it as an image). It shows frames from the finished video at the tightest moments,
cropped around the caption at half size. Check that no caption sits on the mouth or chin, the text is inside its
pill, and nothing is cut at the edges. If something looks wrong, fix it and render again.

### 6. Deliver

Share the MP4, the SRT and the transcript (in claude.ai, the files in `/mnt/user-data/outputs/`). Write a short
message in the user's language:
- what you made, e.g. "The captioned video is ready: the captions sit under your chin and each word lights up as
  you say it."
- the words or names you guessed, with their time, so they can check them.
- one line on changes: they can ask for the bottom placement, another style, bigger text, a fix to a word, or a
  translation.

## Changes after delivery

Don't transcribe again. The work folder keeps everything:
- a word or line fix: edit `lines.txt`, render again.
- another placement or style: render again with the new options. The previous file is replaced unless you pass
  `--suffix` (e.g. `--suffix _v2`). Keep earlier versions when the user wants to compare.
- the sandbox was reset (files gone): start from step 1.

## When things go wrong

`references/troubleshooting.md` covers: blocked internet, uploads too big for the chat, long videos and time
limits, no face or several faces, HDR and rotated phone videos, no speech or music, wrong language detection.
`references/rules.md` explains the placement rules, safe areas and subtitle norms. Read it when the user asks why
something is placed where it is, or wants it changed in a way the options don't cover.
