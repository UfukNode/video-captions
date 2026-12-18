# video-captions

A skill for Claude that burns captions into talking-head videos. Attach a video in claude.ai, write "add
captions", and you get back:

- the video with the captions burned in: one short line at a time, just under the speaker's chin, with each word
  lighting up as it is spoken. The face is never covered.
- an SRT file for YouTube, Premiere Pro, CapCut and other editors.
- the transcript as plain text.

On request it puts standard subtitles at the bottom of the frame instead, inside the Reels/TikTok/Shorts safe
area, or shows a translation over the original speech.

## Install in claude.ai

Code execution has to be on: Settings → Capabilities → "Code execution and file creation" (on newer accounts
"Create and edit files"). No network settings need to change.

Then either:

- **Install it as a skill.** Download `video-captions.zip` from the [latest release](../../releases/latest) and
  upload it under Customize → Skills → + → Upload a skill. It is then available in every chat.
- **Attach it to a chat.** Attach `video-captions.zip`, write "install", and Claude sets it up for that chat.
  Where the account allows it, Claude also offers it as a skill card you can save.

The first video in a new chat takes a little longer, because the speech model (about 820 MB) is downloaded from
this repository.

## Use

Attach a video (claude.ai takes files up to 30 MB) and say what you want:

| You write | You get |
|---|---|
| "add captions" | captions under the chin, each word lighting up as it is spoken |
| "put them at the bottom" | standard subtitles: at most two rows, inside the safe area |
| "classic yellow style" | bold white text with a black outline, the spoken word in yellow |
| "English subtitles" | an English translation over the original speech, and an English SRT |
| "bigger text", "a bit lower", "no word highlighting" | the same video rendered again with that change |

Before rendering, Claude corrects the transcript (names, brands, numbers, punctuation) and lists the words it had
to guess. A correction such as "it's Arkham, not Arkam" only renders again; nothing is transcribed twice.

Turkish and English are tested. Other languages Whisper supports should work but haven't been tested.

## How it works

1. **Speech to words.** [faster-whisper](https://github.com/SYSTRAN/faster-whisper) runs Whisper large-v3-turbo
   on the CPU with word timestamps.
2. **Fixing the text.** Claude rewrites the automatic caption lines: misheard names and terms, spelling, numbers,
   punctuation, and short phrases per line. The words are matched back to the speech for their timing. Rules in
   [transcript-fixing.md](video-captions/references/transcript-fixing.md).
3. **Finding the chin.** MediaPipe Face Landmarker tracks the jaw ten times a second, with OpenCV YuNet as a
   fallback. Each line sits just below the chin as measured during that line and moves down in small steps when
   the head drops.
4. **Rendering.** The captions are drawn in Python and composited by ffmpeg in a single x264 pass. The picture
   behind the caption is blurred and dimmed. The audio is copied untouched. In claude.ai the file is kept under
   29 MB so it can be downloaded.
5. **Checking.** The render measures the gap between jaw and caption over the whole video, counts the moments a
   caption would touch the face (there must be none) and draws a sheet of the tightest frames, which Claude looks
   at before it delivers.

Placement rules, safe areas and subtitle norms: [rules.md](video-captions/references/rules.md).

## Limits

- claude.ai allows 30 MB per uploaded or downloaded file. A 1080p export at about 3.5 Mbit/s fits roughly a
  minute; longer videos need a smaller export or splitting.
- It is built for one main speaker facing the camera. When no face is found it uses the bottom placement.
- Long videos can run into claude.ai's time limit for a single task. Claude Code has neither limit.

## Claude Code

Copy the `video-captions` folder into `~/.claude/skills/`. It needs Python 3.10 or newer and ffmpeg;
`python3 scripts/captions.py setup` installs the Python packages and downloads the model.

## Why the model is in this repository

With its default network setting, claude.ai's sandbox reaches github.com and the package registries, but not
Hugging Face, where Whisper models are usually downloaded from. So [`model/`](model) holds the model, converted to
CTranslate2 with int8 weights and split into parts under 50 MB. Setup clones it with git, joins the parts and
checks every file against the SHA-256 sums pinned in
[model_store.py](video-captions/scripts/model_store.py). Source and conversion are in
[model/README.md](model/README.md).

## Layout

```
video-captions/   the skill: SKILL.md, scripts/, references/, assets/
model/            Whisper large-v3-turbo for CTranslate2, int8, in parts
```

## Licenses

The code is under the MIT license ([LICENSE](LICENSE)). Third-party files:

- Whisper large-v3-turbo weights: OpenAI, MIT ([model/LICENSE](model/LICENSE))
- MediaPipe Face Landmarker model: Google, Apache 2.0
- OpenCV YuNet face detector: MIT
- Inter font: Rasmus Andersson, SIL Open Font License 1.1

Sources and checksums: [NOTICE.md](video-captions/assets/NOTICE.md).
