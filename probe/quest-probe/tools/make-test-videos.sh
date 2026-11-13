#!/usr/bin/env bash
set -euo pipefail
OUT="$(cd "$(dirname "$0")" && pwd)/out"; mkdir -p "$OUT"
FFMPEG=${FFMPEG:-ffmpeg}
COMMON=(-f lavfi -i "testsrc2=size=1280x800:rate=60,noise=alls=18:allf=t+u" -t 10 -pix_fmt yuv420p -b:v 15M -an -movflags +faststart)
if "$FFMPEG" -hide_banner -encoders 2>/dev/null | grep -q h264_nvenc; then H264=h264_nvenc; else H264=libx264; fi
if "$FFMPEG" -hide_banner -encoders 2>/dev/null | grep -q hevc_nvenc; then HEVC=hevc_nvenc; else HEVC=libx265; fi
# NVENC presets are p1..p7 ("-preset 8" makes av1_nvenc fail). Prefer the GPU: libaom on this noisy clip takes ~30 CPU-minutes.
if "$FFMPEG" -hide_banner -encoders 2>/dev/null | grep -q av1_nvenc; then AV1=av1_nvenc; AV1_PRESET=p4; elif "$FFMPEG" -hide_banner -encoders 2>/dev/null | grep -q libsvtav1; then AV1=libsvtav1; AV1_PRESET=8; else AV1=libaom-av1; AV1_PRESET=8; fi
"$FFMPEG" -y "${COMMON[@]}" -c:v "$H264" -profile:v high -pix_fmt yuv420p "$OUT/test_h264.mp4"
"$FFMPEG" -y "${COMMON[@]}" -c:v "$HEVC" -profile:v main -pix_fmt yuv420p "$OUT/test_hevc.mp4"
"$FFMPEG" -y "${COMMON[@]}" -c:v "$AV1" -preset "$AV1_PRESET" -pix_fmt yuv420p "$OUT/test_av1.mp4"
"$FFMPEG" -y "${COMMON[@]}" -c:v "$HEVC" -preset ultrafast -profile:v main444-8 -pix_fmt yuv444p "$OUT/test_hevc444.mp4" || true
"$FFMPEG" -y "${COMMON[@]}" -c:v "$H264" -preset ultrafast -profile:v high444 -pix_fmt yuv444p "$OUT/test_h264_444.mp4" || true
echo "Wrote videos to $OUT"
