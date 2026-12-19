# Caption styles

Twelve styles, numbered as on the style sheet (`captions.py styles [VIDEO]`). Each one is a look that is common in
short-form video today. Pick from what the user says, or from the video when they say nothing. Every style works under
the chin and at the bottom. Fonts are bundled (OFL), so nothing is downloaded.

| # | Name | Look | Font | The word being said | Words at once (chin) |
|---|---|---|---|---|---|
| 1 | `glass` | dark frosted-glass pill, white text | Inter SemiBold | not yet said words are faint, light up | the line (2-4) |
| 2 | `classic` | white bold text, black outline, soft shadow | Inter Bold | turns yellow | the line (2-4) |
| 3 | `bold` | big UPPERCASE, thick outline | Montserrat Black | yellow and slightly bigger; key words green | up to 3 |
| 4 | `beast` | chunky comic capitals, hard shadow, bouncy, tilts | Bangers | yellow, green, red taking turns, bigger | up to 2 |
| 5 | `box` | clean text, a purple chip slides under the spoken word | Poppins Bold | on the chip | up to 4 |
| 6 | `marker` | white text, a highlighter sweeps under the spoken word | Montserrat ExtraBold | dark on a yellow stroke | up to 3 |
| 7 | `label` | white box behind the line, dark text (TikTok's own text look) | TikTok Sans Bold | faint until said | the line |
| 8 | `minimal` | small lowercase, soft shadow, no box | TikTok Sans SemiBold | each word appears as it is said | the line |
| 9 | `serif` | elegant italic serif, soft shadow | Instrument Serif Italic | faint until said; key words gold | up to 4 |
| 10 | `neon` | glowing italic capitals | Poppins Black Italic | lights up cyan with a glow | up to 3 |
| 11 | `impact` | one huge word at a time, punched in | Anton | (one word); key words yellow | 1 |
| 12 | `subtitle` | plain text on a translucent dark bar, like TV or YouTube | Inter SemiBold | no highlighting | the line |

## Which one when

- Talking head, calm or premium (finance, tech, coaching, the default): `glass`.
- The user says "classic", "yellow", "CapCut style", or wants normal subtitles that still feel social: `classic`.
- Hype, sales, podcasts cut into clips, "viral", business talk: `bold`. Many people call this the Hormozi look:
  uppercase Montserrat, thick outline, yellow and green words, two or three words at a time.
- Challenges, gaming, kids, YouTube-style energy: `beast` (the MrBeast-like comic look).
- Tutorials, product demos, clean brand content: `box` or `marker`.
- Content that should look native to TikTok or Reels: `label`.
- Vlogs, aesthetic, lifestyle, "minimal", "clean", "small text": `minimal`.
- Luxury, storytelling, fashion, quotes, "elegant": `serif`.
- Tech, night shots, gaming, "neon", "glow": `neon`.
- Fast hooks, trailers, one-word punches: `impact`.
- Long videos, interviews, accessibility, TV look, translations: `subtitle` or `classic` at the bottom.

## What users say, and what to pass

| They say (TR / EN) | Pass |
|---|---|
| altyazı ekle, normal, şık / add captions, clean | nothing (auto: `glass` under the chin) |
| klasik, sarı, CapCut gibi / classic, yellow | `--style classic` |
| Hormozi tarzı, büyük yazı, viral, kalın / Hormozi style, big bold captions | `--style bold` |
| MrBeast tarzı, renkli, eğlenceli / MrBeast style, colourful, fun | `--style beast` |
| kutu, kelime kutuda, mor / box, word on a pill | `--style box` |
| fosforlu, vurgulu, marker / highlighter | `--style marker` |
| TikTok yazısı, beyaz kutu / TikTok text, white box | `--style label` |
| minimal, sade, küçük harf / minimal, lowercase, aesthetic | `--style minimal` |
| zarif, serif, italik, lüks / elegant, serif, luxury | `--style serif` |
| neon, parlayan / neon, glow | `--style neon` |
| tek kelime, kocaman / one word at a time, huge | `--style impact` |
| altyazı şeridi, TV gibi, YouTube altyazısı / subtitle bar, TV style | `--style subtitle` (usually with `--mode bottom`) |
| a number from the sheet: "3", "5 numara" | that style |

## Options that change a style

- `--color NAME|#RRGGBB`: the highlight colour (the chip, the marker, the glow, the spoken word, and the key words
  of `bold`). For `glass`, `minimal`, `serif`, `impact` and `subtitle` it colours the text instead; for `label` the
  box (the text turns dark or white to stay readable). Names: yellow, green, red, orange, pink, purple, blue, cyan,
  white, black, gold, lime.
- `--karaoke on|off`: word highlighting. Default: on under the chin and in the middle; at the bottom or the top, off
  for glass, classic, label, serif and subtitle (subtitles read better whole), on for the others. Off for imported
  subtitles that have one time per cue.
- `--size 1.15`: bigger or smaller. `--font FILE.ttf`: the user's own font in place of the style's.
- Key words: in `lines.txt`, put a word or phrase between asterisks, `*42 bin dolar*`, and `bold` shows it green,
  `serif` gold, `impact` yellow. Mark one or two per sentence at most, the words that carry the point (a number, a
  name, a verdict). Other styles ignore the marks, so they can stay in the file. Asterisks inside a word (`s***`)
  are kept as written: that's how to blank out a swear word in the text when the user asks.

## Letter case

`bold`, `beast`, `neon` and `impact` write in capitals and `minimal` in lowercase, using Turkish rules for Turkish
(i → İ, ı → I). A foreign name with an i comes out the Turkish way: Bitcoin → BİTCOİN. If the user prefers BITCOIN,
write the name in capitals in `lines.txt`; capitals are kept as they are.

## How the punchy styles cut lines

`bold`, `beast`, `box`, `marker`, `neon`, `serif` and `impact` show a caption line in shorter pieces under the chin
(see the last column above). The pieces are cut at pauses and commas, never after a word that leans on the next one
("ve", "bir", "the") or before one that leans back ("de", "mi", "gibi"), and each piece stays until the next one
arrives, so there is no blank frame between them. `--mode middle` shows the same pieces at mid-height, for the
punchy look on a video without a face (B-roll, a screen recording). At the bottom or the top every style follows the
subtitle rules instead (two rows at most, or one with `--rows 1`), with its size capped so two rows fit.
