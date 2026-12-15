#!/usr/bin/env bash
# Copy CopperPilotSLM into the ESP32-S3 firmware's SPIFFS data folder under the file names the
# firmware expects (it hard-codes /data/stories260K.bin and /data/tok512.bin).
# The original TinyStories files are moved to firmware/esp32s3-llm/data-orig/ (outside the SPIFFS
# image, which only has room for one model). Restore with: install_to_firmware.sh --restore
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; fw="$here/../firmware/esp32s3-llm"; data="$fw/data"; orig="$fw/data-orig"
if [ "${1:-}" = "--restore" ]; then
  cp "$orig/stories260K.bin" "$orig/tok512.bin" "$data/"; echo "Restored the TinyStories model."; exit 0
fi
mkdir -p "$orig"
[ -f "$orig/stories260K.bin" ] || cp "$data/stories260K.bin" "$data/tok512.bin" "$orig/"
cp "$here/weights/copperpilot-slm.bin" "$data/stories260K.bin"
cp "$here/weights/copperpilot-tok2048.bin" "$data/tok512.bin"
echo "Installed CopperPilotSLM. Now: cd firmware/esp32s3-llm && idf.py build && idf.py -p <S3_PORT> flash monitor"
echo "On the touchscreen: tap Prompt and type a question (e.g. cli?)."
