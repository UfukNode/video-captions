# Bundled files: sources and licenses

| File | What it is | Source | License | sha256 |
|---|---|---|---|---|
| fonts/Inter-SemiBold.ttf | caption font (glass style) | Inter by Rasmus Andersson, github.com/rsms/inter | SIL Open Font License 1.1 (fonts/OFL.txt) | 0dc98e8aa59585394880f25ab89e6d915ad5134522e961b046ca51fad3a18255 |
| fonts/Inter-Bold.ttf | caption font (classic style) | same | same | 0cb1bc1335372d9e3a0cf6f5311c7cce87af90d2a777fdeec18be605a2a70bc1 |
| models/face_landmarker.task | MediaPipe Face Landmarker (face mesh, float16) | storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/ | Apache License 2.0 | 64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff |
| models/face_detection_yunet_2023mar.onnx | OpenCV YuNet face detector (fallback) | github.com/opencv/opencv_zoo, models/face_detection_yunet | MIT (models/LICENSE-yunet.txt) | 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4 |

Downloaded at run time, not bundled:
- Speech model: OpenAI Whisper large-v3-turbo (MIT), converted to CTranslate2 with int8 weights. It is kept in
  the `model/` folder of this skill's GitHub repository (github.com/UfukNode/video-captions), where its source,
  conversion and checksums are listed, and checked against those checksums after the download. If GitHub can't be
  reached, setup falls back to the float16 copy `mobiuslabsgmbh/faster-whisper-large-v3-turbo` on Hugging Face.
  It runs through the `faster-whisper` package (MIT) pinned to 1.2.1.
- Python packages from PyPI when missing: numpy, pillow, opencv-python-headless, faster-whisper; dulwich only when
  the git command is missing.
