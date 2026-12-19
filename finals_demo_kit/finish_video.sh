#!/usr/bin/env bash
# Turn a raw screen recording into finals-demo.mp4 (on your Desktop by default) and check the
# 10 minute limit. Then copy it to finals/video/finals-demo.mp4 on the zihad-patwary branch.
# Set DEST=/some/path/finals-demo.mp4 to write somewhere else.
#
#   ./finals_demo_kit/finish_video.sh ~/Desktop/recording.mov
#   ./finals_demo_kit/finish_video.sh ~/Desktop/recording.mov 4.5 562
#        trims to start at 4.5 s and end at 562 s of the raw file
#
# Needs ffmpeg and ffprobe (on a Mac: brew install ffmpeg).
# Output: H.264 video and AAC audio, playable in a browser and on GitHub's download link.
# The script refuses to finish if the result would be 10:00 or longer.

set -u
KIT="$(cd "$(dirname "$0")" && pwd)"
IN="${1:?give the raw recording, for example ~/Desktop/recording.mov}"
START="${2:-0}"
END="${3:-}"
LIMIT=599          # seconds; the course limit is 10 minutes including titles
if [ -d "$HOME/Desktop" ]; then DEST="${DEST:-$HOME/Desktop/finals-demo.mp4}"; else DEST="${DEST:-$HOME/finals-demo.mp4}"; fi

command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || {
  echo "ffmpeg is not installed. On a Mac: brew install ffmpeg"; exit 1; }

dur() { ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"; }
RAW="$(dur "$IN")"
echo "raw recording: ${RAW} s"

if [ -n "$END" ]; then LEN="$(python3 -c "print($END - $START)")"; else LEN="$(python3 -c "print($RAW - $START)")"; fi
if python3 -c "import sys; sys.exit(0 if $LEN <= $LIMIT else 1)"; then :; else
  echo "the trimmed video would be ${LEN} s, over the ${LIMIT} s limit. Trim more or cut a section."
  exit 2
fi

mkdir -p "$(dirname "$DEST")"
TRIM=(-ss "$START")
[ -n "$END" ] && TRIM+=(-to "$END")
ffmpeg -y -v error -i "$IN" "${TRIM[@]}" \
  -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p" \
  -c:v libx264 -preset medium -crf "${CRF:-23}" -c:a aac -b:a 128k -movflags +faststart "$DEST" || exit 1

OUTLEN="$(dur "$DEST")"
SIZE="$(du -h "$DEST" | cut -f1)"
echo "wrote $DEST: ${OUTLEN} s, ${SIZE}"
python3 -c "import sys; sys.exit(0 if $OUTLEN < 600 else 1)" && echo "length check: under 10 minutes" \
  || { echo "length check FAILED: 10 minutes or longer"; exit 2; }
echo "GitHub refuses files over 100 MB. If the size above is larger, rerun with CRF=28 in front of the command."
