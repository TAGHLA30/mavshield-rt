# Voice notes

Engine: Piper TTS 1.9.1 (GPL-3.0-or-later, run only as a tool), offline, no account or key.
Default voice: `en_GB-alba-medium` (one line, `VOICE=`, in `make_audio.sh`). Length scale 1.1, then ffmpeg
highpass 80 Hz and loudnorm I=-16.

Samples of the same two sentences (`audio/voice_test_*.wav`, not in git; run `./voice_test.sh`):

| file | licence of the voice |
|---|---|
| voice_test_en_GB-alba-medium.wav | CC BY 4.0 (needs credit) - default |
| voice_test_en_US-ryan-high.wav | CC BY-NC-SA 4.0 (non-commercial) |
| voice_test_en_US-hfc_female-medium.wav | CC BY-NC-SA 4.0 (non-commercial) |
| voice_test_en_US-lessac-high.wav | Lessac Blizzard 2013 licence (registration form, terms unclear: avoid) |
| voice_test_en_US-libritts_r-medium.wav | CC BY 4.0 - too fast (6.5 s for 10 s of the others), the old voice |

Credit to show if you use alba: "Synthetic voice: Piper TTS, en_GB-alba-medium (CC BY 4.0)".
The voice was chosen by licence and speaking speed. It was not listened to by the assistant: play the
samples and switch `VOICE=` if you prefer another (check its licence first).
