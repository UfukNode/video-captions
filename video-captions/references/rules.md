# Placement, safe areas and subtitle rules

Read this when the user asks why captions sit where they do, or wants a change the options don't cover.

## Contents
1. Under the chin (default for short talking heads)
2. Bottom, top and middle placement
3. Moving chosen stretches
4. Safe areas of the apps
5. Subtitle norms used for the bottom placement and the SRT
6. Look and motion
7. Two languages at once

Which placement `--mode auto` picks: the bottom for videos over 3 minutes, videos without a face in most frames and
videos with two or more people in most frames; under the chin otherwise. The picture can say more than that: scan
draws `scan.png`, frames from across the video with the bottom and top subtitle lines, so text already on screen is
seen before the captions go there. The styles themselves are described in `styles.md`.

## 1. Under the chin (default for short talking heads)

The caption should read like part of the shot, close to the face where the viewer is already looking, without
ever covering the mouth or chin. Every number below scales with the frame: they are for a 1080 px wide portrait
video.

- The chin is tracked 10 times a second. MediaPipe's jaw line is used, with OpenCV YuNet's face box as a fallback.
  The jaw point sits slightly under the visible chin, which is the safe side.
- The pill's base (the caption's box, in the styles without a pill) sits 16 px under the speaker's typical jaw line (the 75th percentile of the jaw while captions are
  shown). On a 1080x1920 talking head that lands on the collar, around y 840-1000.
- Each caption drops in 20 px steps where the jaw comes lower during it. The check runs from 0.5 s before to 0.5 s
  after the caption, so a nod just before a line doesn't touch it.
- Calm motion: while lines follow each other on one pill, the pill holds still. It rises only when the coming lines
  want at least 60 px less, and only as far as the lines of the next 3 s allow. A typical 2-minute take gets about
  5-7 moves instead of dozens.
- In a wide (16:9) frame with the speaker off-centre, the pill sits under the face, one position per run of lines.
  Portrait frames keep it centred.
- No room under the chin inside the safe area (a close-up, the face low in the frame): the line goes above the head
  if there is room, otherwise to the bottom of the safe area. The report counts these as "above" or "tight".
- No face at all (screen recordings, B-roll): the whole video uses the bottom placement.
- `--shift` changes the gap to the jaw (+ lower, - closer, never under 4 px).

## 2. Bottom, top and middle placement

For "en alta", "normal altyazı", "kurallara uygun": classic subtitles whose bottom edge stays on the safe line.
- Portrait 9:16: cue bottom at 79% of the height (y 1517 of 1920), so the app's caption, name and buttons don't
  cover it. With `--safe ads`: 65% (y 1248).
- Wide 16:9: 7.5% above the bottom edge (y 999 of 1080), inside the title-safe area.
- Square/4:5: 10% above the bottom.
- Two-row cues keep the bottom row on the same line as one-row cues and grow upward.

`--mode top` ("üste al"): the same subtitles hanging from the top safe line, growing downward: 10% from the top in
portrait (14% with `--safe ads`, under the app's top bar), 7.5% in 16:9, 8% in square frames. This is where
broadcast and streaming subtitles go when the bottom holds text that is part of the picture.

`--mode middle` ("ortaya koy"): the short lines of the chin placement, one at a time, centred at mid-height. Made
for videos without a face; over a face they cover it, and the render report counts the moments ("over the face").

`--shift` moves any of them down (+) or up (-) by pixels; captions never leave the frame.

## 3. Moving chosen stretches

`--place 0:10-0:25=top,1:02-1:10=bottom` moves the captions whose middle falls in a stretch to the top, the middle
or the bottom, and leaves the rest where the mode puts them; `1:02-end` runs to the end. Use it for a lower third, a
title card, a chart with labels at the bottom, or a stretch where the speaker leans low. The captions keep their kind
(short lines stay short lines, subtitles stay subtitles), and a caption that changes place starts afresh: a pill
never slides across the frame. Under the chin, a moved caption is placed without the chin track, so the report
checks it against the face box.

## 4. Safe areas of the apps

Areas of a 1080x1920 frame that the app's interface covers, so text there gets hidden:

| App | Regular posts (approx.) | Ads (official templates) |
|---|---|---|
| Instagram/Facebook Reels | bottom ~320 px, right ~120 px, top ~110 px | bottom 35% (672 px), top 14%, sides 6% |
| TikTok | bottom ~320 px, right ~140 px | bottom 660 px, right 120 px from y 840 |
| YouTube Shorts | bottom ~380 px, right ~150 px | bottom 672 px, right 192 px |

The default keeps the bottom 21% (~400 px) and side margins clear, which is safe on all three for regular posts.
Sources: Meta's Reels/Stories safe-zone guidance (14% top / 35% bottom / 6% sides), the Shorts and TikTok ad
templates, and creator safe-zone guides (2026).

## 5. Subtitle norms used for the bottom placement and the SRT

From Netflix's Timed Text Style Guide (general requirements and the Turkish guide):
- At most 2 rows; keep one row unless the text needs more. A subtitle whose text fits in one row is one row, so a
  short sentence never gets broken in two. `--rows 1` makes every subtitle one row (more subtitles, each shorter),
  which some creators prefer on vertical video. Translated subtitles follow the same rules ("See you tomorrow."
  is one row).
- 42 characters a row in 16:9. In a portrait or square frame the row length follows the frame width: 32 characters
  at 52 px text in 1080 px. `--cpl N` sets it by hand; a row too long for the safe width may use up to 90% of the
  frame, and beyond that the text is made smaller until it fits. The SRT uses the same cues as the bottom
  placement, so it fits the frame when an editor or app shows it.
- A caption line too long for one subtitle is cut by the same rules as the automatic lines: at commas and pauses,
  not after "ve" or "the", not between a number and its unit.
- On screen 5/6 s at least, 7 s at most; cues sit two frames apart. A short phrase said quickly joins the
  subtitle next to it when both fit as they are and no sentence is left half-shown ("Hazır mısın? / O zaman
  başlayalım."); otherwise it appears up to 0.2 s early and the next subtitle up to 0.2 s late. One row of few
  characters can still be too little for very fast speech: the srt step then says how many stay under 5/6 s, and
  two rows or longer rows fix it.
- Reading speed: Turkish adult programs up to 17 characters a second, English up to 20. Fast speech can exceed
  it. The report counts such cues and names the fastest three; verbatim captions can't slow the speaker down, so
  shorten only when asked.
- Break rows after punctuation, before conjunctions, never between an article/adjective and its noun, a first name
  and a surname, or a verb and its auxiliary or negation. Avoid a single short word on a row.
- Turkish style points: numbers 1-9 in words in running text, digits above 9; apostrophes on suffixed proper
  nouns; ellipsis as one character (…); no ellipsis or dash when a sentence continues into the next subtitle.

## 6. Look and motion

Glass (default):
- Capsule rgba(16,16,20,0.6), 1 px inner edge at 10% white, a faint highlight along the top.
- Behind the capsule the picture is blurred (sigma 14), dimmed (x0.45) and desaturated (x0.5), so a white shirt
  doesn't glow through.
- Text: Inter SemiBold 52 px, white. With karaoke, words not yet spoken show at 45% and light up over 0.14 s as
  they are said.
- Motion:
  - A pill grows in with a run's first line: 0.26 s, scale 0.9 → 1, rising 6 px.
  - A line fades in, rising 7 px out of a 5 px blur, over 0.2 s.
  - Between lines on one pill, the old line leaves in 0.08 s. A wider line makes the pill grow before it
    arrives; a narrower line waits until the old text is gone. No letter ever stands outside the pill.
  - A run ends with a 0.16 s fade.
- Timing:
  - A line appears 0.08 s before its first word.
  - It stays until 0.6 s after its last word, or until the next line starts.
  - It is on screen 0.3 s at least.

Classic: Inter Bold, white, black outline (~8% of the size) and a soft shadow; with karaoke the word being said is
yellow. No box, so no blur behind.

The other styles (`styles.md`):
- Sizes, outlines, shadows and glows are shares of the text size, so a style looks the same at any resolution.
  Rows are sized from the font's real ink (accented capitals, descenders), so Turkish capitals like İ, Ş, Ğ never
  touch the box or the next row.
- Entrances: pop (from 85-130% to full size with a slight overshoot, 0.16 s), bounce (a springier pop with a small
  tilt that straightens, 0.34 s), fade (0.12 s), or none. The punchy styles' pieces replace each other with no blank
  frame between them; a caption that nothing follows fades out in 0.1 s.
- The word being said: grows a few percent (bold, beast, neon), takes the accent colour, sits on a chip that slides
  from word to word in 0.1 s (box), or gets a highlighter stroke that sweeps under it in 0.12 s and turns the
  letters dark (marker). The spacing between words leaves room for the growing word and the outline, so words never
  touch.
- Text without an outline (minimal, serif, neon) gets a soft dark halo right behind the letters, so it still reads
  over a white shirt or a bright sky.

## 7. Two languages at once

`--bilingual LANG` (bottom placement): the original on top, the translation under it at 80% of the size in a pale
yellow (#FFE7A3), the pair's bottom on the safe line. Each language keeps its own cue timing: the original follows
its words, the translation shows whole over its sentence. This is the usual layout of bilingual subtitles on
streaming services and language-learning channels: the line the viewer reads first on top, the second one smaller
and calmer.
