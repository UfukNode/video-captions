# Speech model

OpenAI Whisper large-v3-turbo, converted to CTranslate2 for faster-whisper with int8 weights: 814 MB instead of
1.6 GB in float16.

- Source: [openai/whisper-large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo), revision
  `41f01f3fe87f28c78e2fbf8b568835947dd65ed9`.
- Converted with CTranslate2 4.8.3 and Transformers 4.57.6:

  ```
  ct2-transformers-converter --model openai/whisper-large-v3-turbo --output_dir out \
      --quantization int8 --copy_files tokenizer.json preprocessor_config.json
  ```

- `config.json`, `tokenizer.json`, `preprocessor_config.json` and `vocabulary.json` are the same files as in the
  float16 conversion [mobiuslabsgmbh/faster-whisper-large-v3-turbo](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo).
- `model.bin` is split into 45 MiB parts, `model.bin.part00` to `model.bin.part17`. git on GitHub doesn't take
  files over 100 MB, and Git LFS files are served from a host that claude.ai's sandbox can't reach. To join them:

  ```
  cat model.bin.part* > model.bin
  ```

- `SHA256SUMS` lists every file and the joined `model.bin`. The skill checks the joined files against the same
  sums.

Compared with the float16 model quantized to int8 when it loads, on CPU, it gave the same words on a 40 s Turkish
clip and a 30 s English clip, with word timings within 20 ms. On a third clip, 35 s of Turkish, 3 of 103 words
came out differently.

License: MIT, Copyright (c) 2022 OpenAI ([LICENSE](LICENSE)).
