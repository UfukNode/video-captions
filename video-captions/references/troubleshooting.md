# When things go wrong

## setup says NOT READY

- `[BLOCKED]`: neither github.com nor Hugging Face could be reached, so the speech model can't be downloaded. The
  default model comes from github.com, which claude.ai's default network level ("package managers only") allows,
  so this means the chat's sandbox has no internet at all. It is a one-time setting the user changes, not
  something to work around. Tell them:
  - Free/Pro/Max: Settings → Capabilities → "Create and edit files" (older name "Code execution and file
    creation") on → "Use the internet while making files" (on some accounts "Allow network egress") on. The default
    level is enough.
  - Team/Enterprise: an owner turns network access on under Organization settings → Capabilities.
  - Then open a new chat and attach the video again.
- `[FAILED] ... doesn't match its checksum`: the model download was cut off or damaged. Run setup again; it starts
  over.
- `[MISSING] faster-whisper: pip failed`: PyPI is unreachable, meaning internet access is off entirely. Same
  setting as above.
- `[MISSING] ffmpeg`: outside claude.ai, ffmpeg must be installed (Windows: `winget install Gyan.FFmpeg`, Mac:
  `brew install ffmpeg`).
- No face finder works: only the bottom placement is possible; render with `--mode bottom` and say so.

## The video can't be attached, or is too big

The claude.ai docs list 30 MB per file for the code environment. Phone videos are often 100-500 MB. Options for
the user, simplest first:
- Export or compress the video smaller before attaching: 1080p, about 4-6 Mbit/s. A minute is then ~40 MB, so
  shorter clips or 720p for longer ones. CapCut, the phone's share sheet ("reduce size"), or HandBrake's "Fast
  1080p30" preset all do it. The captions are drawn at the video's own resolution, so a 1080p export still gives
  sharp text.
- Split a long video into parts of a minute or two and caption each.
- Use Claude in Cowork (desktop app) or Claude Code with the video in a local folder: no upload limit, and the same
  skill works there.

## The download is too big or fails

In claude.ai renders are capped at 29 MB (`--max-mb auto`). If the user says big downloads work for them, render
with `--max-mb 0` for full quality. If a capped long video looks soft, suggest splitting it or the local route.

## It takes too long, or a step was cut off

- Run transcribe and render in the background with nohup and poll the log (see SKILL.md).
- A step that stopped carries on when run again: transcribe from `words.partial.json` (saved as it goes), a render
  of a video over 3 minutes from its finished 1-minute parts. Where commands have a hard time limit, add
  `--budget 240` (seconds): the step stops by itself in time, prints `NOT FINISHED`, and the same command continues.
- Speed: sound over 3 minutes is already decoded in batches (about 5x real time on 4 cores). For render,
  `--preset veryfast` (bigger file, slightly softer at the size cap). `--model small` needs Hugging Face, which
  claude.ai's default network setting blocks, and makes more Turkish mistakes; use it only locally and only if
  time matters more than accuracy.
- `--preview` renders 10 seconds in a few seconds: use it to agree on a style before a long render.
- More about long videos, sound files and chapters: `long-videos.md`.

## Transcription problems

- Wrong language detected (e.g. Turkish detected as Azerbaijani): pass `--lang tr`.
- Names keep coming out wrong: add them to `--prompt "..."` and transcribe again, or fix them in lines.txt.
- Music or loud background: Whisper may skip lines or invent text in pure music. Check `transcript.txt` against
  the times. Delete invented lines in lines.txt; don't add lines that were not spoken.
- "no speech found": the video has no voice, or no audio track. Tell the user.
- Two languages in one video: transcribe with the main language; fix the other language's words by hand.

## Style problems

- Words look crowded or the text too big for the frame: `--size 0.9`, or a calmer style (`glass`, `classic`).
- Foreign names in capitals come out the Turkish way (BİTCOİN) in `bold`, `beast`, `neon` and `impact`: write the
  name in capitals in `lines.txt` (BITCOIN) if the user prefers that.
- Key words are not coloured: only `bold`, `serif` and `impact` colour `*marked*` words; the marks must close
  (`*42 bin*`), and words with asterisks inside (`s***`) are left as written.
- The user's font lacks a letter (Turkish ğ, ş, ı): that word is drawn in Inter instead. Suggest a font with
  Turkish letters if many words fall back.
- Other scripts: the bundled fonts cover Latin (Turkish included), and Inter also Cyrillic and Greek. Arabic,
  Hebrew, Hindi, Thai, Chinese, Japanese and Korean show as empty boxes. Ask the user for a font file that has the
  script (Google's Noto Sans family has one for each, e.g. Noto Sans Arabic, Noto Sans JP) and pass `--font`; check
  the first render's `check.png` closely, these scripts are untested here.
- Translated captions don't light up word by word: translations show whole, because word order differs between
  languages.

## Placement problems

- `placements: ... tight`: close-ups where the face fills the frame. The line had to go to the bottom of the safe
  area and may touch the chin. Offer the bottom placement for the whole video, or smaller text (`--size 0.9`).
- Several people: the pill follows the largest face. For interviews with two people side by side, the bottom
  placement is usually better.
- Pill too far from the chin: `--shift -10`. Too close: `--shift 20`.
- Text over important on-screen graphics at the bottom (a lower third, a chart's labels, a ticker): `--mode top`
  for the whole video, or `--place 0:12-0:31=top` for the stretches where it shows (`scan.png` and `check.png` show
  them). `--shift` in bottom mode (negative moves it up) is the small fix.
- The video already has captions burned in (a downloaded reel, an export with CapCut captions): they can't be
  removed here, and new captions in the same place collide with them. The scan sheet shows it. Tell the user, and
  offer the placement that stays clear of the old ones (often `--mode top`), or ask for the version without
  captions.
- `over the face` in the report: captions at the top, the middle or the bottom overlap the face in the counted
  checks. On a talking head, the chin placement is the one that never does.

## Links and imported subtitles

- `fetch` prints `[BLOCKED]`: the sandbox can't reach the site. claude.ai's default network level allows package
  registries and GitHub, not video sites; ChatGPT's sandbox only package registries. Ask for the file (or only the
  sound of a long video), or for the transcript pasted from YouTube ("Show transcript" under the description, select
  all, copy), and `import` it.
- The site asks to sign in or to prove it is not a bot: sites do that to cloud servers. Same way out.
- `import` says "no timed text found": the paste lost its times (some copies keep only the text). Ask for it again
  with the times, or for the file. A text without times can still be tidied into a transcript by hand, but it can't
  make subtitles.
- Automatic captions come without punctuation or capitals: add the sentence ends in `lines.txt` (a blank row ends
  a sentence) and fix the names, as for a Whisper transcript.
- The guessed language is wrong (it guesses only Turkish and English): `import FILE --lang de --force-lines`.

## Picture problems

- HDR phone videos (HLG/Dolby Vision) are tone-mapped to normal SDR colours. That is the safe choice for social
  apps, but colours can shift a little; the summary line says "HDR".
- Rotated phone files are handled: the frame size shown is the upright one.
- Variable frame rate is kept as it is in videos up to 3 minutes; longer ones, rendered in parts, come out at a
  constant frame rate. Either way the sound is copied unchanged, so lip sync can't drift.
- The output is H.264 MP4, which every app and editor accepts.
