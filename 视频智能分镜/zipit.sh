#!/usr/bin/env bash
# 将技能目录打包为 VideoShotSplitter.zip
# 解压后得到 VideoShotSplitter/ 目录；
# 不包含 .venv、输出目录、.gitignore、zipit.sh 与缓存文件。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_NAME="VideoShotSplitter"
OUT_ZIP="$SCRIPT_DIR/$PKG_NAME.zip"

STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

# 先拷贝到暂存目录，顶层目录名即为 VideoShotSplitter
mkdir -p "$STAGE_DIR/$PKG_NAME"
rsync -a \
  --exclude=".gitignore" \
  --exclude="zipit.sh" \
  --exclude="$PKG_NAME.zip" \
  --exclude=".venv" \
  --exclude="video_scene_split_output" \
  --exclude="__pycache__" \
  --exclude="*.pyc" \
  --exclude=".DS_Store" \
  "$SCRIPT_DIR"/ "$STAGE_DIR/$PKG_NAME"/

# 在暂存目录内打包，避免把输出文件自身或临时文件路径带进压缩包
rm -f "$OUT_ZIP"
(cd "$STAGE_DIR" && zip -rq "$OUT_ZIP" "$PKG_NAME")

echo "已生成: $OUT_ZIP"
