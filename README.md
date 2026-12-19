# video-captions

A skill for Claude that captions videos and writes transcripts. Attach a video in claude.ai, write "add captions",
and you get it back with the captions burned in, plus an SRT file and the transcript. Twelve styles cover the caption
looks common on Reels, TikTok, Shorts and YouTube: name one, give its number, or leave it to Claude.

![Four of the twelve styles, each word lighting up as it is said](docs/demo.webp)

- **Short talking-head clips**: one short line at a time just under the speaker's chin, each word lighting up as
  it is said. The line follows the chin and never covers the face.
- **Long videos, podcasts, screen recordings**: normal subtitles at the bottom, inside the apps' safe area, one or
  two rows. A scan of the video picks the placement, and Claude looks at frames from it: where text is already on
  screen at the bottom, the subtitles go to the top, for the whole video or only those seconds. Any placement can be
  asked for: under the chin, middle, bottom, top, or "move them up between 0:10 and 0:25".
- **Transcripts**: only the text, if that's what you want: in paragraphs, with times, as SRT and VTT, translated.
  From a video, a sound file, subtitles you already have, or a YouTube link (its own subtitles, no speech model
  needed).
- **Translations**: burned in, both languages at once, an SRT per language, or subtitle tracks the viewer switches
  on and off.
- **Sound files**: from an M4A or MP3 alone it writes the SRT, the WebVTT file, the transcript and YouTube
  chapters. That is also how a long video gets past claude.ai's 30 MB upload limit.

Before rendering, Claude corrects the transcript (names, brands, numbers, punctuation) and tells you which words it
had to guess. Turkish and English are tested.

## Styles

![The twelve styles on one sheet, numbered](docs/styles.jpg)

| # | Name | Look | Font |
|---|---|---|---|
| 1 | `glass` | white text on a dark frosted-glass pill; words not yet said are faint | Inter SemiBold |
| 2 | `classic` | white bold text with a black outline; the spoken word turns yellow | Inter Bold |
| 3 | `bold` | big capitals, two or three words at a time, the spoken word yellow, key words green (the "Hormozi style") | Montserrat Black |
| 4 | `beast` | chunky comic capitals with a hard shadow, bouncing, colours taking turns (the "MrBeast style") | Bangers |
| 5 | `box` | a purple chip slides under the spoken word | Poppins Bold |
| 6 | `marker` | a highlighter stroke sweeps under the spoken word | Montserrat ExtraBold |
| 7 | `label` | dark text on a white box, like TikTok's own text | TikTok Sans Bold |
| 8 | `minimal` | small lowercase with a soft shadow; words appear as they are said | TikTok Sans SemiBold |
| 9 | `serif` | italic serif, key words in gold | Instrument Serif Italic |
| 10 | `neon` | glowing italic capitals; the spoken word lights up cyan | Poppins Black Italic |
| 11 | `impact` | one huge word at a time | Anton |
| 12 | `subtitle` | plain text on a translucent dark bar, like TV subtitles | Inter SemiBold |

Every style works under the chin and at the bottom, and takes another colour ("make it red", "#FF3366"), another
size or your own font file. In `bold`, `serif` and `impact` Claude marks the one or two words per sentence that
carry the point. Ask which styles there are and Claude draws this sheet on your own video, so you can pick a
number. Creator names only describe a look; this project has no connection to them. More in
[styles.md](video-captions/references/styles.md).

## Fonts

![The eleven bundled fonts, each with a Turkish and an English sample](docs/fonts.png)

The fonts ship with the skill, so the captions look the same in claude.ai and on a computer: eleven files from seven
families in [assets/fonts](video-captions/assets/fonts).

- **License.** All are under the SIL Open Font License 1.1: free to use in any video, commercial ones included, and
  to ship with the skill. Each family's license text sits next to its files.
- **Letters.** Every bundled font covers the Turkish letters (ç ğ ı İ ö ş ü, â î û), and Inter also covers Cyrillic
  and Greek. A word with a character its style's font lacks is drawn in Inter (Instrument Serif has no ₺, for one).
- **Your own font.** Attach a .ttf file and say "use this font" (`--font FILE`); it takes the place of the style's
  font. Its license is yours to check.

Sources and checksums: [NOTICE.md](video-captions/assets/NOTICE.md).

## Install

### claude.ai

Code execution has to be on: Settings → Capabilities → "Code execution and file creation" (on newer accounts
"Create and edit files"). The default network setting is enough.

Then either:

- **Install it as a skill.** Download `video-captions.zip` from the [latest release](../../releases/latest) and
  upload it under Customize → Skills → + → Upload a skill. It is then available in every chat.
- **Attach it to a chat.** Attach `video-captions.zip` and write "install". Claude sets it up for that chat and
  sends the style sheet. Where the account allows it, Claude also offers it as a skill card you can save.

Without a release at hand, zip the `video-captions` folder of this repository yourself, with the folder at the
root of the zip.

The first video in a new chat takes longer, because the speech model (about 820 MB) is downloaded from this
repository first.

### Claude Code

Copy the `video-captions` folder into `~/.claude/skills/`. It needs Python 3.10 or newer and ffmpeg. The first run
installs the Python packages and downloads the model; `python3 scripts/captions.py setup` does the same by hand. On
a computer there is no file size limit, and with an NVIDIA GPU set up for CUDA the speech model runs on it.

## Use

Attach a video (claude.ai takes files up to 30 MB) and say what you want, in any language:

| You write | You get |
|---|---|
| "add captions" | captions under the chin (`glass`), or subtitles at the bottom for a long video |
| "Hormozi style", "neon", "style 7" | that style |
| "make it green", "bigger text", "a bit lower" | the same video again with that change |
| "put them at the bottom", "normal subtitles" | subtitles at the bottom: two rows at most, inside the safe area |
| "one row only", "shorter rows" | every subtitle in one row; or fewer characters a row |
| "put them at the top", "in the middle" | subtitles from the top of the safe area; or short lines at mid-height |
| "there's text on screen from 0:10 to 0:25, move them up" | those seconds at the top, the rest where it was |
| "transcript of this video", "what does he say" | the transcript in paragraphs and with times, plus SRT and VTT |
| a YouTube link | its own subtitles turned into the transcript and SRT (where the sandbox can reach YouTube) |
| "no word highlighting" | whole lines, nothing lighting up |
| "show me first" | a 10-second preview, ready in seconds |
| "English subtitles" | the captions translated, burned in, with an English SRT |
| "Turkish and English together" | the original with the translation under it, smaller |
| "just the SRT" | the SRT, the WebVTT file and the transcript, no video |
| "YouTube chapters" | a chapter list for the description, checked against YouTube's rules |
| "it's Arkham, not Arkam" | the fix, rendered again; nothing is transcribed twice |

The files: `<name>_captioned.mp4` (the style, placement or language is added to the name when it isn't the
default), `<name>_subtitles.srt` and `.vtt`, `<name>_transcript.txt` (paragraphs) and `<name>_transcript_timed.txt`
(each paragraph with its time), and on request `<name>_chapters.txt` and `<name>_subtitled.mp4` (the video with
switchable subtitle tracks).

## Subtitle rows

A subtitle at the bottom (or the top) has two rows at most, and a sentence that fits in one row stays in one row:
"Oyuncu sayısı azdır." is never broken in two. Ask for "one row" and every subtitle is one row; the sentences are
then shared out over more, shorter subtitles. The row length follows the frame (42 characters in 16:9, about 32 in
a portrait frame) and can be set ("rows of 30 characters"). Translated subtitles follow the same rules. The SRT
does too, so it fits the frame when your editor shows it.

## Transcripts and links

Ask for the transcript and you get the text without a video render: `<name>_transcript.txt` in paragraphs,
`<name>_transcript_timed.txt` with the time of each paragraph, the SRT and the VTT, and on request a translation of
each.

- **From a file**: a video or a sound file, transcribed by the speech model and corrected by Claude (names, terms,
  numbers, punctuation).
- **From subtitles you already have**: an SRT or VTT file, YouTube's json3 captions, or YouTube's transcript copied
  from the video page (under the description: "Show transcript", select all, copy, paste into the chat). They are
  imported as they are, with their times, so nothing needs to be transcribed.
- **From a link**: Claude gets the video's own subtitles with [yt-dlp](https://github.com/yt-dlp/yt-dlp) (the
  uploaded ones first, then the automatic ones), or its sound when it has none. claude.ai's sandbox usually can't
  reach video sites, so in a chat this works only where the network setting allows it; with Claude Code on a
  computer it works directly. Otherwise paste the transcript as above. Use it for videos you own or may use.

## ChatGPT

ChatGPT takes skills in the same format (upload the zip under its skills settings). This has not been tested there.
What is known about its sandbox: it installs packages from PyPI but can't reach GitHub or Hugging Face, so the speech
model can't be downloaded and setup reports that. Everything else works without it: imported subtitles and pasted
YouTube transcripts become transcripts, SRT and VTT files, translations, chapters, and burned-in subtitles. For speech
to text, use claude.ai or Claude Code, or ChatGPT's own transcription of an attached sound file, which gives the text
without times.

## Long videos and sound files

A video over 3 minutes gets subtitles at the bottom in `classic`, as does a video without a face or with several
people: two rows at most, 42 characters a row in 16:9, each on screen for 5/6 s to 7 s, as subtitle guidelines ask.
Details in [long-videos.md](video-captions/references/long-videos.md).

- **The 30 MB limit.** A long video usually has to go as sound only: a 30-minute talk as M4A at 128 kb/s is about
  29 MB, and an hour fits at 64 kb/s mono (`ffmpeg -i video.mp4 -vn -ac 1 -c:a aac -b:a 64k sound.m4a`). The SRT
  made from it goes into YouTube, Premiere, CapCut or DaVinci Resolve. A burned-in long video is kept under 29 MB,
  at 720p or 540p when the bitrate would be too low for the full size.
- **Stopping and carrying on.** Transcription saves its words as it goes, and a long video renders in 1-minute
  parts. If a step is cut off, the same command carries on where it stopped.
- **Chapters.** For a video over about 5 minutes Claude offers YouTube chapters: it finds where the topic changes,
  and the script checks the list against YouTube's rules (the first at 0:00, at least three, each 10 s or longer).
- **Translations** of a long video usually go out as one SRT per language.

## Speed

Measured on a copy of claude.ai's sandbox (4 CPU cores, no GPU):

| Step | Time |
|---|---|
| scan | 5 s |
| speech to text, 35 s clip | 21 s |
| speech to text, 8 min 18 s recording | 98 s (5.1x real time) |
| finding the chin, 35 s clip | 4 s |
| rendering 35 s of 1080x1920 at 30 fps | 26 s |
| SRT and transcript from a finished transcript | under 1 s |

A 35-second clip takes about a minute of computing, plus the time Claude spends on the transcript. Video at 60 fps
renders more slowly.

## How it works

1. **Scan.** Reads the file and looks for faces in 12 to 40 frames: chin or bottom, the style, how long the work
   will take and whether the result fits in 30 MB. It also draws a sheet of frames with the subtitle lines on it,
   which Claude looks at for text already on screen.
2. **Speech to words.** [faster-whisper](https://github.com/SYSTRAN/faster-whisper) runs Whisper large-v3-turbo on
   the CPU (int8) with word timestamps. Up to 3 minutes the sound is read in 30-second windows, one after the
   other; longer sound is cut at pauses and decoded in batches of eight pieces. Words Whisper stretched over a
   pause get their usual length back.
3. **Fixing the text.** Claude rewrites the automatic caption lines: misheard names and terms, spelling, numbers,
   punctuation, short phrases per line. The words are matched back to the speech for their timing. Rules in
   [transcript-fixing.md](video-captions/references/transcript-fixing.md).
4. **Finding the chin.** MediaPipe Face Landmarker tracks the jaw ten times a second, with OpenCV YuNet as a
   fallback. Each line sits just below the chin as measured during that line and moves down in small steps when the
   head drops.
5. **Rendering.** The captions are drawn in Python (Pillow) and composited by ffmpeg in a single x264 pass; a long
   video is rendered in parts and joined without re-encoding. The sound is copied as it is. In claude.ai the file
   is kept under 29 MB so it can be downloaded.
6. **Checking.** The render measures the gap between jaw and caption over the whole video, counts the moments a
   caption would touch the face (there must be none) and draws a sheet of the tightest frames, which Claude looks
   at before it delivers.

Placement rules, safe areas and subtitle norms: [rules.md](video-captions/references/rules.md).

## Limits

- claude.ai takes 30 MB per uploaded file and may not let you download a bigger one. A 1080p export at about
  3.5 Mbit/s fits roughly a minute. The captioned video is kept under 29 MB as well, so 1080p keeps its full size
  up to about 100 seconds at 30 fps, or 50 at 60 fps; a longer video comes back at 720p or 540p. The scan says
  which before rendering. For full quality, take the SRT into an editor or use Claude Code.
- Chin captions are made for one main speaker facing the camera; with no face or several people the subtitles go to
  the bottom. Who speaks is not detected, but names can be added to the caption lines.
- The fonts cover Latin scripts (Turkish included), Cyrillic and Greek. For Arabic, Hebrew, Hindi, Thai, Chinese,
  Japanese or Korean, attach a font that has the script (for example from the Noto family). Those scripts, and
  languages written without spaces, are untested.
- Translated captions show as whole lines; they don't light up word by word. So do imported subtitles that have one
  time per cue.
- Links need a sandbox that can reach the site; claude.ai's default network setting doesn't reach video sites.

## FAQ

**Does my video go anywhere?** The skill sends it nowhere: it is processed in the chat's sandbox in claude.ai, or on
your computer with Claude Code. The only downloads are Python packages from PyPI, the speech model from this
repository and, when you give a link, that video's subtitles or sound. No API keys, no paid services.

**Why is the speech model in this repository?** With its default network setting, claude.ai's sandbox reaches
github.com and the package registries but not Hugging Face, where Whisper models usually come from. So
[`model/`](model) holds Whisper large-v3-turbo converted to CTranslate2 with int8 weights, split into parts under
50 MB. Setup clones it, joins the parts and checks every file against the SHA-256 sums pinned in
[model_store.py](video-captions/scripts/model_store.py). Source and conversion: [model/README.md](model/README.md).

**Bitcoin comes out as BİTCOİN.** The capital-letter styles follow Turkish rules for Turkish (i → İ). Ask for the
name in capitals ("write BITCOIN") and it stays as written.

**Can I edit the captions myself?** Import the SRT into your editor, or tell Claude what to change and it renders
again from the same transcript.

**Setup says the internet is blocked.** Settings → Capabilities → turn on "Use the internet while making files" (on
some accounts "Allow network egress"); the default level is enough. Then start a new chat.

## Command line

Claude runs everything through one script, which also works by hand:

```
python3 video-captions/scripts/captions.py setup
python3 video-captions/scripts/captions.py scan VIDEO
python3 video-captions/scripts/captions.py transcribe VIDEO --lang tr --prompt "Bitcoin, Arkham"
python3 video-captions/scripts/captions.py measure VIDEO
python3 video-captions/scripts/captions.py render VIDEO --style bold --color green
python3 video-captions/scripts/captions.py render VIDEO --mode bottom --rows 1 --place 0:10-0:25=top
python3 video-captions/scripts/captions.py srt VIDEO --translation en
python3 video-captions/scripts/captions.py import subtitles.srt --video VIDEO
python3 video-captions/scripts/captions.py fetch "https://www.youtube.com/watch?v=..."
python3 video-captions/scripts/captions.py mux VIDEO
python3 video-captions/scripts/captions.py chapters VIDEO --file draft.txt
python3 video-captions/scripts/captions.py styles VIDEO
```

`captions.py <command> --help` lists every option. Each video gets a work folder (`captions-work/<name>/`) where
`lines.txt` holds the caption lines to edit and `lines_<lang>.txt` the translations.

## Development

```
pip install numpy pillow opencv-python-headless pytest   # and ffmpeg on the PATH
pytest tests -q
```

The tests cover the text rules, the styles on four frame sizes, timing, reading subtitle and transcript files, and
every command end to end on generated videos (fetch on a link served from the test itself). They use a made-up transcript, so they need neither the speech model nor faster-whisper. GitHub Actions runs
them on every push. `python docs/make_images.py` redraws the README images.

```
video-captions/    the skill: SKILL.md, scripts/, references/, assets/ (fonts, face models, NOTICE.md)
model/             Whisper large-v3-turbo for CTranslate2, int8, in parts
tests/             pytest suite
docs/              README images and the script that makes them
```

## Licenses

The code is under the MIT license ([LICENSE](LICENSE)). Third-party files:

- Whisper large-v3-turbo weights: OpenAI, MIT ([model/LICENSE](model/LICENSE))
- MediaPipe Face Landmarker model: Google, Apache 2.0
- OpenCV YuNet face detector: MIT
- Fonts, all under the SIL Open Font License 1.1: Inter, Montserrat, Bangers, Poppins, Instrument Serif, Anton,
  TikTok Sans

faster-whisper (MIT) and the other Python packages are installed from PyPI at run time. Sources and checksums:
[NOTICE.md](video-captions/assets/NOTICE.md).
