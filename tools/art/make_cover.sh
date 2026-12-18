#!/usr/bin/env bash
# Turn captured frames (capture_cover.mjs) into the portfolio cover: an AV1 WebM and an H.264 MP4 loop, a poster,
# and the 800x600 home-page tile.
#   tools/art/make_cover.sh <frames_dir> <out_dir> [poster_frame]
set -euo pipefail
F=${1:?frames dir}; O=${2:?out dir}; P=${3:-60}
mkdir -p "$O"
# 1280x800 frames -> 960x600 video (16:10), 30 fps from 60 fps steps (every other frame)
ffmpeg -y -loglevel error -framerate 60 -i "$F/f%04d.png" -vf "fps=30,scale=960:600:flags=lanczos" \
  -c:v libaom-av1 -crf 34 -b:v 0 -cpu-used 6 -row-mt 1 -pix_fmt yuv420p -an "$O/dead-weight-cover.webm"
ffmpeg -y -loglevel error -framerate 60 -i "$F/f%04d.png" -vf "fps=30,scale=960:600:flags=lanczos" \
  -c:v libx264 -crf 24 -preset slow -pix_fmt yuv420p -movflags +faststart -an "$O/dead-weight-cover.mp4"
poster=$(printf "%s/f%04d.png" "$F" "$P")
ffmpeg -y -loglevel error -i "$poster" -vf "scale=960:600:flags=lanczos" -quality 82 "$O/dead-weight-cover-poster.webp"
# the tile: a 4:3 crop around the action (right of centre, where the heap is)
ffmpeg -y -loglevel error -i "$poster" -vf "crop=1000:750:280:25,scale=800:600:flags=lanczos" -quality 80 "$O/dead-weight.webp"
ls -la "$O"
