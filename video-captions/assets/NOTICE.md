# Bundled files: sources and licenses

## Fonts

All fonts are under the SIL Open Font License 1.1; each family's license text is next to it in `fonts/`.
`G` is `https://raw.githubusercontent.com/google/fonts/main/ofl`.

| File | Used by | Source | License file | sha256 |
|---|---|---|---|---|
| Inter-SemiBold.ttf | glass, minimal and serif fallback, subtitle | Inter by Rasmus Andersson, github.com/rsms/inter | Inter-OFL.txt | 0dc98e8aa59585394880f25ab89e6d915ad5134522e961b046ca51fad3a18255 |
| Inter-Bold.ttf | classic; fallback of the other styles | same | Inter-OFL.txt | 0cb1bc1335372d9e3a0cf6f5311c7cce87af90d2a777fdeec18be605a2a70bc1 |
| Montserrat-Black.ttf | bold | github.com/JulietaUla/Montserrat, fonts/ttf/ | Montserrat-OFL.txt | ea67b37f8776eebea135cd1fe9adeaf6f9427683e8dc11ab8398b6be5f102c60 |
| Montserrat-ExtraBold.ttf | marker | same | Montserrat-OFL.txt | d3ac6a843d3ba6d5cafd44cf39e437055c8aed7e261010f595f57d3c7b3e2c1b |
| Bangers-Regular.ttf | beast | G/bangers/ | Bangers-OFL.txt | 4160a7311de9342674cce9160cde9fcbb30f48190397d86ff1b70b455af65824 |
| Poppins-Bold.ttf | box | G/poppins/ | Poppins-OFL.txt | 983676516167748b74de6f4771fb384c664fd913acb8b471122ecacf5da5ea6c |
| Poppins-BlackItalic.ttf | neon | G/poppins/ | Poppins-OFL.txt | f4852ca89c29f69d800e14f097ed4d1f0a0cc454e9f77d73bfd6db1f71c287a0 |
| InstrumentSerif-Italic.ttf | serif | G/instrumentserif/ | InstrumentSerif-OFL.txt | 08939b8bdf534afec24ae0ef5e03f948940cd9a8fe08e7fecbad040e62327385 |
| Anton-Regular.ttf | impact | G/anton/ | Anton-OFL.txt | a4ba3a92350ebb031da0cb47630ac49eb265082ca1bc0450442f4a83ab947cab |
| TikTokSans-Bold.ttf | label | instance of G/tiktoksans/TikTokSans[opsz,slnt,wdth,wght].ttf at wght 700 | TikTokSans-OFL.txt | d3223f7d7314336cff3397077269ad6279508aa40b837818d0974de60c31812f |
| TikTokSans-SemiBold.ttf | minimal | same, at wght 600 | TikTokSans-OFL.txt | c572c72785838eca59b187bbe188b6d437761ade0357f02361fe575503e7a979 |

The two TikTok Sans files are static instances of the variable font, made with fontTools' `varLib.instancer` at
wdth 100, opsz 36, slnt 0 and the weight above, so every Pillow build draws the same weight. TikTok Sans
declares no Reserved Font Name, so the instances keep the name; they are modified versions under the same license.
Every font covers the Turkish letters (ç ğ ı İ ö ş ü, â î û). Instrument Serif has no ₺ sign; a word with a
character its font lacks is drawn in Inter.

## Face models

| File | What it is | Source | License | sha256 |
|---|---|---|---|---|
| models/face_landmarker.task | MediaPipe Face Landmarker (face mesh, float16) | storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/ | Apache License 2.0 | 64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff |
| models/face_detection_yunet_2023mar.onnx | OpenCV YuNet face detector (fallback) | github.com/opencv/opencv_zoo, models/face_detection_yunet | MIT (models/LICENSE-yunet.txt) | 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4 |

## Downloaded at run time, not bundled

- Speech model: OpenAI Whisper large-v3-turbo (MIT), converted to CTranslate2 with int8 weights. It is kept in
  the `model/` folder of this skill's GitHub repository (github.com/UfukNode/video-captions), where its source,
  conversion and checksums are listed, and checked against those checksums after the download. If GitHub can't be
  reached, setup falls back to the float16 copy `mobiuslabsgmbh/faster-whisper-large-v3-turbo` on Hugging Face.
  It runs through the `faster-whisper` package (MIT) pinned to 1.2.1.
- Python packages from PyPI when missing: numpy, pillow, opencv-python-headless, faster-whisper; dulwich only when
  the git command is missing.
