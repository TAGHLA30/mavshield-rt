#!/bin/sh
# One WAV per narration block: block N of narration.txt -> audio/scene(N+1).wav
# (part 1, the title, has no voice; the blocks belong to parts 2..9 of the timeline).
# Piper TTS, offline. Voice: en_US-libritts_r-medium (CC BY 4.0, see AUDIO_NOTES.md).
# First time: python3 -m venv .venv-tts && .venv-tts/bin/pip install piper-tts
#             .venv-tts/bin/python -m piper.download_voices --download-dir voice en_US-libritts_r-medium
# Another speaker of this voice: SPEAKER=12 ./make_audio.sh   (0..903)
set -eu
cd "$(dirname "$0")"
SPEAKER=${SPEAKER:-0}
mkdir -p audio
rm -f audio/scene*.wav
n=1
# one block = one paragraph (separated by an empty line)
awk -v RS= '{ gsub(/\n/, " "); print }' narration.txt | while IFS= read -r block; do
    n=$((n + 1))
    out=$(printf 'audio/scene%02d.wav' "$n")
    printf '%s\n' "$block" | .venv-tts/bin/python -m piper -m voice/en_US-libritts_r-medium.onnx \
        -s "$SPEAKER" -f "$out" >/dev/null 2>&1
    .venv-tts/bin/python - "$out" <<'PY'
import sys, wave
with wave.open(sys.argv[1]) as w:
    print(f"{sys.argv[1]}: {w.getnframes() / w.getframerate():.1f} s")
PY
done
