#!/bin/sh
# Same two sentences with each downloaded voice -> audio/voice_test_<voice>.wav (length_scale 1.1,
# highpass 80 Hz, loudnorm I=-16). Download a voice first:
#   .venv-tts/bin/python -m piper.download_voices --download-dir voice en_US-lessac-high
set -eu
cd "$(dirname "$0")"
mkdir -p audio
T="MAVShield-RT checks every message for rate, flight state, replay, signature, and source. The fake DISARM is blocked, and the drone keeps flying."
for m in voice/*.onnx; do
    v=$(basename "$m" .onnx)
    printf '%s\n' "$T" | .venv-tts/bin/python -m piper -m "$m" --length-scale 1.1 -f "audio/raw_$v.wav" >/dev/null 2>&1
    ffmpeg -v error -y -i "audio/raw_$v.wav" -af "highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11" -ar 22050 "audio/voice_test_$v.wav"
    rm -f "audio/raw_$v.wav"
    echo "audio/voice_test_$v.wav"
done
