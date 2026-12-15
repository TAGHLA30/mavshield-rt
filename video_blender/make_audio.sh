#!/bin/sh
# One WAV per narration block: block N of narration.txt -> audio/sceneNN.wav (N = 1..9).
# Piper TTS, offline. Change the voice here (one line), then run ./make_audio.sh and
# blender -b --python assemble.py :
VOICE=en_GB-alba-medium        # also downloaded: en_US-ryan-high, en_US-hfc_female-medium, en_US-lessac-high, en_US-libritts_r-medium
LENGTH=1.1                     # Piper length_scale (bigger = slower)
# First time: python3 -m venv .venv-tts && .venv-tts/bin/pip install piper-tts
#             .venv-tts/bin/python -m piper.download_voices --download-dir voice $VOICE
set -eu
cd "$(dirname "$0")"
mkdir -p audio
rm -f audio/scene*.wav
n=0
awk -v RS= '{ gsub(/\n/, " "); print }' narration.txt | while IFS= read -r block; do
    n=$((n + 1))
    out=$(printf 'audio/scene%02d.wav' "$n")
    printf '%s\n' "$block" | .venv-tts/bin/python -m piper -m "voice/$VOICE.onnx" \
        --length-scale "$LENGTH" -f "audio/raw.wav" >/dev/null 2>&1
    ffmpeg -v error -y -i audio/raw.wav -af "highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11" -ar 44100 "$out"
    d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$out")
    echo "$out: $d s, $(printf '%s' "$block" | wc -w) words"
done
rm -f audio/raw.wav
