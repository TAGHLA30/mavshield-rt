# Voice notes

- Engine: Piper TTS 1.9.1 (offline, installed with `pip install piper-tts` in `.venv-tts/`). No account, no API key.
- Voice: `en_US-libritts_r-medium` (one speaker of the LibriTTS-R model; `SPEAKER=<0..903>` picks another).
- Voice licence: **CC BY 4.0** (LibriTTS-R, https://www.openslr.org/141/). Attribution needed when the video is published, for example:
  "Synthetic voice: Piper TTS, en_US-libritts_r-medium (LibriTTS-R, CC BY 4.0)".
- Piper (`piper-tts` 1.9.1) is GPL-3.0-or-later (checked in the package metadata). We only run it as a tool; no Piper code is part of the repository.
- Rejected: `ryan` and `hfc_male` voices (CC BY-NC-SA, non-commercial); `lessac` (own Blizzard licence, not checked in detail).
- The voice is synthetic and was not listened to by the assistant that generated it: play `audio/scene*.wav` once before publishing.
- Voice files are not in git (`audio/` is ignored): run `./make_audio.sh` to create them.
