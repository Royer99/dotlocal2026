#!/usr/bin/env bash
#
# record_backup.sh — record an MP4 of a clean rehearsal run as a venue failsafe.
#
# Use this T-2h at the venue (or T-24h at home) to produce a backup MP4 you can
# play if the live demo breaks beyond recovery. Stores under recordings/.
#
# Requires ffmpeg (brew install ffmpeg) and Screen Recording permission for
# Terminal in System Settings > Privacy & Security > Screen Recording.

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

if ! command -v ffmpeg &>/dev/null; then
  echo "ERROR: ffmpeg not installed. Install with:  brew install ffmpeg" >&2
  exit 1
fi

mkdir -p recordings

TS=$(date +%Y%m%dT%H%M%S)
SESSION="${1:-backup_${TS}}"
OUT="recordings/${SESSION}.mp4"
LOG="recordings/${SESSION}.log"

echo "=== record_backup ==="
echo "  session: ${SESSION}"
echo "  output:  ${OUT}"
echo

# Reset to a clean cluster state — fresh indexes, fresh memory for this session.
echo "Resetting cluster state…"
make reset >/dev/null
.venv/bin/python scripts/reset_session.py "${SESSION}" >/dev/null

# Auto-detect the screen device index. The device numbering varies by Mac
# (iPhones/cameras get listed first), so a hard-coded "1" produces a black
# capture from someone else's iPhone camera. Look up "Capture screen 0".
DEVICE_LIST=$(ffmpeg -f avfoundation -list_devices true -i "" 2>&1 | grep -E "(AVFoundation|\[)" || true)
echo
echo "Available capture devices:"
echo "${DEVICE_LIST}"
echo

DETECTED_SCREEN_IDX=$(echo "${DEVICE_LIST}" | grep -E "\[[0-9]+\] Capture screen 0" | grep -oE '\[[0-9]+\]' | head -1 | tr -d '[]')
if [[ -z "${DETECTED_SCREEN_IDX}" ]]; then
  echo "ERROR: could not find 'Capture screen 0' device. Available list above." >&2
  echo "Override manually: SCREEN_DEVICE=N:none bash record_backup.sh" >&2
  exit 1
fi
SCREEN_DEVICE="${SCREEN_DEVICE:-${DETECTED_SCREEN_IDX}:none}"

echo "Using screen device: [${SCREEN_DEVICE}]   (auto-detected '${DETECTED_SCREEN_IDX}' = Capture screen 0)"

# Recording will run for up to 5 minutes. The demo completes in ~2 minutes
# but we leave headroom for slow first-run cases.
MAX_DURATION=300

echo "Recording starts in 5 seconds. Bring the demo terminal window to the front."
echo "(Set SCREEN_DEVICE=N:none in env if device 1 is wrong.)"
sleep 5

echo "Recording ${SCREEN_DEVICE} → ${OUT} (max ${MAX_DURATION}s)…"
ffmpeg -y -hide_banner -loglevel warning \
  -f avfoundation -framerate 30 -capture_cursor 1 -i "${SCREEN_DEVICE}" \
  -c:v libx264 -preset veryfast -pix_fmt yuv420p \
  -t "${MAX_DURATION}" \
  "${OUT}" &
FFMPEG_PID=$!

# Run the demo; capture stdout to a log alongside the mp4 for cross-reference.
PYTHONUNBUFFERED=1 .venv/bin/python -u agent/run_demo.py --session "${SESSION}" 2>&1 | tee "${LOG}"

# Give ffmpeg a moment to flush, then stop.
sleep 2
kill -INT "${FFMPEG_PID}" 2>/dev/null || true
wait "${FFMPEG_PID}" 2>/dev/null || true

echo
echo "=== done ==="
echo "  mp4: ${OUT}"
echo "  log: ${LOG}"
echo
echo "Test playback BEFORE the event:"
echo "  1. open ${OUT}              # default player"
echo "  2. Verify resolution looks good at projector pixel density"
echo "  3. Skim end-to-end: agent decides hybrid, creates indexes, runs benchmark,"
echo "     inserts design_decisions. ~2 minutes runtime."
echo "  4. If the recording cropped the wrong region, set SCREEN_DEVICE to the"
echo "     correct index from the device list above and re-run."
