#!/usr/bin/env bash
# Regenerate the test audio fixtures used by the e2e transcription test.
# Requires: pip install piper-tts  (first run downloads a voice model ~63 MB)
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p testdata/piper

MODEL_DIR="testdata/piper"
VOICE="en_US-lessac-medium"
for ext in onnx onnx.json; do
  URL="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/${VOICE}.${ext}"
  [ -f "$MODEL_DIR/$VOICE.$ext" ] || curl -sL -o "$MODEL_DIR/$VOICE.$ext" "$URL"
done

MODEL="$MODEL_DIR/$VOICE.onnx"
piper --model "$MODEL" --output_file testdata/dictation1.wav <<< \
  "Hello world. This is a test of the Whisper Free dictation application."
piper --model "$MODEL" --output_file testdata/command1.wav <<< "press enter"
piper --model "$MODEL" --output_file testdata/details.wav <<< \
  "my email is jasper at example dot com and my phone number is five five five one two three four"

echo "Fixtures written to testdata/ (gitignored)."
