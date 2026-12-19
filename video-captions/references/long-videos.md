# Long videos, sound files, YouTube

Anything over 3 minutes counts as long: a YouTube video, a podcast, a lesson, a webinar. Viewers read long videos
differently from a 30-second reel: they want normal subtitles at the bottom that stay out of the way, not one big
line under the chin. `scan` and `render --mode auto` decide that on their own; this page is what to tell the user
and what else to offer.

## What a long video gets by default

- Subtitles at the bottom, `classic` (white, black outline), no word highlighting: two rows at most, 42 characters a
  row in 16:9 (fewer in portrait), 5/6 s to 7 s each, two frames apart. `subtitle` (dark bar) is the other usual
  choice. Any style can be asked for.
- The SRT and a WebVTT file with the same cues, and the transcript in paragraphs, plain and with times.
- One row per subtitle on request (`--rows 1`), or another row length (`--cpl`); the top of the frame where the
  bottom holds text that is part of the picture (`--mode top`, or `--place` for some stretches).
- If the user asks for chin captions on a long video anyway, `--mode chin` gives them.

## The 30 MB limit in claude.ai

claude.ai takes uploads up to 30 MB a file, and a finished file above that may not download. A long video is
usually bigger.

- **Send only the sound.** A 30-minute talk as M4A at 128 kb/s is about 29 MB; mono at 64 kb/s fits an hour, plenty
  for speech recognition, which listens at 16 kHz mono anyway. Editors export it (CapCut/Premiere: export audio
  only; on a Mac, QuickTime "Export As > Audio Only"; on a computer with ffmpeg:
  `ffmpeg -i video.mp4 -vn -ac 1 -c:a aac -b:a 64k sound.m4a`). From a sound file the skill makes the SRT, the
  VTT, the transcript and chapters, everything except the burned-in video. YouTube, Premiere, CapCut, DaVinci and
  most players take the SRT directly, and on YouTube viewers can switch it on and off and auto-translate it.
- **Burned-in on a long video:** the render keeps the file under 29 MB, so the picture goes out smaller (720p or
  540p) when the bitrate would be too low for the full size; `scan` says which in advance. For full quality, burn
  it in with Claude Code or the scripts on a computer (no size limit there), or import the SRT into the editor.

## Time

On claude.ai's 4 cores (measured on a copy of the sandbox):

- Speech: clips up to 3 minutes run about 2.4x real time; longer sound is decoded in batches at about 5x
  (8 minutes of talk in about 1.5 minutes, an hour in about 12).
- Chin tracking: about 4x real time. The bottom placement doesn't need it.
- Render: roughly 1-1.5x real time for 1080p at 30 fps, slower at 60 fps.

Tell the user the estimate from `scan` before you start.

## Commands that stop and carry on

Run long steps in the background and poll the log (see SKILL.md). Two steps also survive being stopped:

- `transcribe` saves what it has in `words.partial.json` as it goes: on a long recording after each group of about
  4 minutes of speech (a little over a minute of work on 4 cores), on a short one every 15 s. Run the same command
  again and it carries on after the last saved piece.
- `render` cuts videos over 3 minutes into 1-minute parts in the work folder (`parts/`). Run the same command
  again and it renders only the missing parts, then joins them without re-encoding and copies the sound in one
  piece. Changing the captions or the options starts the parts over.
- `--budget SECONDS` makes either command stop by itself before a group or part that would not end in time, print
  `NOT FINISHED` and exit with code 3. A run always finishes at least one group or part, so a budget under about
  two minutes is not kept. Use it where commands have a hard time limit (for example `--budget 240` when a
  foreground command may only run 5 minutes), then run the same command until it prints its final line.

## Chapters for YouTube

YouTube makes chapters from a list of times in the description: the first at 0:00, at least three, each at least
10 seconds long, in order. Offer them for any video over about 5 minutes.

1. Read `transcript.txt` (one sentence a row, each with its start time) and find where the topic changes. Aim for
   a chapter every 2-6 minutes; a 10-minute video has 3-5, an hour 8-15.
2. Write a draft, one chapter a row: `0:00 Intro`, `2:15 Why the price fell`. Titles short (2-6 words), in the
   video's language, saying what the part is about, not "Part 2". Times on the sentence that opens the topic.
3. `python3 $S chapters VIDEO --file draft.txt` checks the rules and writes `<name>_chapters.txt`. Fix what it
   reports and run it again.
4. Give the user the list to paste into the YouTube description.

## A transcript, or a video on YouTube

- The transcript files come with every render and every `srt`: `<name>_transcript.txt` in paragraphs and
  `<name>_transcript_timed.txt` with each paragraph's time, ready for a blog post, show notes or a summary.
- A video already on YouTube: its own subtitles are the light route (`fetch URL`, or the transcript the user pastes
  from "Show transcript", then `import`). They need no speech model and no upload. Automatic captions have no
  punctuation, so fix the sentence ends in `lines.txt` before writing the files. See SKILL.md, "Links".

## Translations on a long video

- An SRT per language is usually what a long video needs: write `lines_<lang>.txt` (one block per sentence block of
  `lines.txt`) and run `srt VIDEO --translation <lang>`. Translate in chunks of about 40 sentence blocks and check
  that the block count still matches after each chunk.
- `mux VIDEO` puts the original and every translation into the MP4 as subtitle tracks that viewers switch on and
  off (VLC, QuickTime, most phone players). No re-encode, so it takes seconds and the picture stays as it was.
  Instagram and TikTok ignore such tracks: for them, burn the subtitles in.
- `render --bilingual <lang>` burns the original and the translation in together at the bottom.

## Several speakers

Podcasts and interviews: `scan` reports when two or more people are on screen most of the time, and auto mode puts
the subtitles at the bottom, where they don't jump between faces. The transcript does not say who speaks; if the
user wants names, add them in `lines.txt` as a short prefix on the row where the speaker changes ("Ali: ...") and
they show in the subtitles.
